import hashlib
import hmac
import json
import time
import uuid
from datetime import timedelta
from unittest.mock import patch

import httpx
import pyotp
from cryptography.fernet import Fernet
from django.contrib.auth.models import Permission, User
from django.core import mail
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import connection
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from . import jobs, voice
from .models import (
    Account,
    AIModel,
    Audit,
    Card,
    Conversation,
    Course,
    Enrollment,
    Generated,
    Job,
    Note,
    Order,
    Receipt,
    Slot,
    TaskRoute,
    Usage,
)


@override_settings(
    DATA_KEYS=[Fernet.generate_key().decode()],
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
    AI_MODEL="",
    TRANSCRIBE_MODEL="",
    SPEECH_MODEL="",
    FEATURES={"registration": True},
    NEWS_FEEDS=[],
)
class PlatformTests(TestCase):
    def setUp(self):
        cache.clear()
        self.student = self.actor("student")
        self.teacher = self.actor("teacher", "teach")
        self.outside = self.actor("elsewhere", "teach")
        self.mod = self.actor("moderator", "moderate", "analytics")
        self.client = APIClient()
        self.login(self.student)

    def actor(self, name, *perms):
        u = User.objects.create_user(name, name + "@example.org", "Example-1234567")
        u.user_permissions.add(
            *Permission.objects.filter(
                content_type__app_label="study", codename__in=perms
            )
        )
        return Account.objects.create(user=u, verified=True)

    def login(self, actor):
        self.client.force_login(actor.user)

    def post(self, op, status=200, **body):
        url = op[1:] if op.startswith("/") else "do/" + op
        r = self.client.post("/api/v1/" + url, body, format="json")
        self.assertEqual(r.status_code, status, r.content[:500])
        return r.json()

    def area(self, name="classes"):
        r = self.client.get("/api/v1/area/" + name)
        self.assertEqual(r.status_code, 200)
        return r.json()

    def state(self):
        return self.client.get("/api/v1/state").json()

    def test_api_contracts(self):
        spec = self.client.get("/api/v1/openapi.json").json()
        self.assertIn("/api/v1/do/assign", spec["paths"])
        self.assertIn("/api/v1/summary", spec["paths"])
        self.assertEqual(self.state()["language"], "es")
        self.assertEqual(set(self.state()), set(self.client.get("/api/state").json()))
        self.assertEqual(self.client.get("/about/").status_code, 200)
        self.assertEqual(self.client.get("/api/v1/summary").status_code, 403)
        self.assertIn(
            "frame-ancestors 'none'",
            self.client.get("/api/state")["Content-Security-Policy"],
        )
        self.client.logout()
        self.assertEqual(self.client.get("/api/v1/area/classes").status_code, 403)
        c = APIClient(enforce_csrf_checks=True)
        self.assertEqual(
            c.post("/api/v1/account/register", {}, format="json").status_code, 403
        )

    def test_legacy_defaults_and_isolation(self):
        self.post("/note", text="private Spanish")
        chat = self.post("/chat", mode="Lead")
        test = self.post("/start", mode="quick")
        self.post("/language", language="he")
        s = self.state()
        self.assertEqual(s["pack"]["dir"], "rtl")
        self.assertEqual(s["prefs"]["dialect"], "he-IL")
        self.assertFalse(s["notes"] or s["resume"] or s["chats"])
        self.post("/chat", id=chat["id"], status=404)
        self.post("/cancel", id=test["id"], status=404)
        self.post("/preferences", dialect="es-PR", status=400)
        for level in range(7):
            self.post("/preferences", mode="Manual", fixed=level)
            r = self.post("/start", skill="reading")
            self.assertEqual(r["current"]["level"], level)
        self.post("/note", text="private Hebrew")
        self.post("/language", language="es")
        self.assertEqual(self.state()["resume"], test)
        self.assertEqual(self.state()["notes"][0]["text"], "private Spanish")
        self.assertEqual(len(self.client.get("/api/v1/export").json()["all_notes"]), 2)

    def test_encrypted_fields_and_rotation(self):
        from django.conf import settings

        k1, k2 = settings.DATA_KEYS[0], Fernet.generate_key().decode()
        with self.settings(DATA_KEYS=[k1]):
            self.post("/note", text="private note")
        with connection.cursor() as c:
            c.execute("SELECT text FROM study_note")
            self.assertNotIn("private note", c.fetchone()[0])
        with self.settings(DATA_KEYS=[k2, k1]):
            call_command("rotate_fields", verbosity=0)
        with self.settings(DATA_KEYS=[k2]):
            self.assertEqual(Note.objects.get().text, "private note")

    def test_registration_verification_reset(self):
        self.client.logout()
        params = dict(
            username="newaccount",
            email="new@example.org",
            password="Test-9-483920-example",
        )
        self.post("/account/register", **params)
        self.assertTrue(jobs.run_one())
        token = mail.outbox[-1].body.split("#verify=")[1].split()[0]
        self.post("/login", status=400, **params)
        self.post("/account/verify", token=token, password=params["password"])
        self.post("/account/verify", status=400, token=token)
        self.post("/login", **params)
        self.client.logout()
        self.post("/account/forgot", email=params["email"])
        jobs.run_one()
        token = mail.outbox[-1].body.split("#reset=")[1].split()[0]
        self.post("/account/reset", token=token, password="Another.12.passage")
        self.post("/login", status=400, **params)

    def test_mfa_replay_and_revocation(self):
        c = APIClient()
        c.force_login(self.student.user)
        key = self.post("setup-mfa", current="Example-1234567")["secret"]
        code = pyotp.TOTP(key).now()
        self.post("confirm-mfa", otp=code)
        self.assertIsNone(c.get("/api/state").json()["name"])
        self.client.logout()
        self.post("/login", status=400, username="student", password="Example-1234567")
        self.post(
            "/login",
            status=400,
            username="student",
            password="Example-1234567",
            otp=code,
        )
        Account.objects.filter(pk=self.student.pk).update(last_step=-1)
        self.post("/login", username="student", password="Example-1234567", otp=code)

    def test_personal_deck_idempotent_sync(self):
        self.post("import", deck="phrases", tsv="bad\nrow", status=400)
        for i in [1, 0]:
            self.assertEqual(
                self.post("import", deck="phrases", tsv="#separator:tab\nhoy\ttoday")[
                    "added"
                ],
                i,
            )
        card = self.area("training")["cards"][0]
        event = dict(id=card["id"], grade=2, version=0, token=str(uuid.uuid4()))
        self.login(self.outside)
        self.assertTrue(self.post("sync", events=[event])["conflicts"])
        self.login(self.student)
        for i in range(2):
            self.assertFalse(self.post("sync", events=[event])["conflicts"])
        event["token"] = str(uuid.uuid4())
        self.assertTrue(self.post("sync", events=[event])["conflicts"])
        self.assertEqual(Card.objects.get().version, 1)

    def invite(self):
        self.login(self.teacher)
        school = self.post("school", name="Club", seats=1)["id"]
        room = self.post("room", school=school, title="Morning")["id"]
        member = self.post("invite", room=room, student="student")["id"]
        self.assertEqual(self.area()["students"], [])
        self.login(self.student)
        self.post("accept", id=member, consent=True)
        self.login(self.teacher)
        return room, member

    def lesson(self, **params):
        return self.post(
            "save",
            approved=True,
            title="Breakfast",
            band=2,
            objective="Ask for water",
            rights="Original",
            units=[
                dict(
                    week=1,
                    text="Quiero agua.",
                    question="Quiero ___.",
                    answer="agua",
                    audio="Agua",
                )
            ],
            **params,
        )["id"]

    def test_teacher_scope_revisions_consent_and_revocation(self):
        self.post("school", name="Club", seats=2, status=403)
        self.post("/chat", topic="PRIVATE CHAT")
        room, member = self.invite()
        self.assertNotIn("PRIVATE CHAT", json.dumps(self.area()))
        rev = self.lesson()
        self.lesson(id=str(Course.objects.get().pk))
        self.post("assign", room=room, revision=rev)
        row = self.area()["assignments"][0]
        self.assertEqual(row["version"], 1)
        self.login(self.outside)
        self.assertFalse(self.area()["students"])
        self.post("assign", id=member, revision=rev, status=404)
        self.post("feedback", id=row["id"], text="secret", status=404)
        self.login(self.student)
        self.assertNotIn("answer", self.area()["assignments"][0]["lesson"]["units"][0])
        self.post(
            "complete", revision=rev, assignment=row["id"], index=0, answer="AGUA"
        )
        url = "/verify/" + row["id"]
        self.assertEqual(self.client.get(url).status_code, 200)
        self.post("revoke", id=member)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.login(self.teacher)
        self.assertEqual(self.area()["students"], [])
        self.post("feedback", id=row["id"], text="secret", status=404)

    @override_settings(VIDEO_ORIGIN="https://video.example.org")
    def test_scheduling_seats_and_links(self):
        room, m = self.invite()
        start = (timezone.now() + timedelta(minutes=5)).isoformat()
        slot = self.post("slot", room=room, start=start, minutes=30)["id"]
        self.post("slot", room=room, start=start, minutes=30, status=403)
        second = self.post("invite", room=room, student="elsewhere")["id"]
        self.login(self.outside)
        self.post("accept", id=second, consent=True, status=403)
        self.post("book", id=slot, status=404)
        self.login(self.student)
        self.post("book", id=slot)
        self.assertTrue(
            self.post("join", id=slot)["url"].startswith("https://video.example.org/")
        )
        key = Slot.objects.get().room_key
        self.post("revoke", id=m)
        self.assertNotEqual(Slot.objects.get().room_key, key)
        self.post("join", id=slot, status=403)

    def test_moderation_and_reviews(self):
        self.login(self.teacher)
        rev = self.lesson()
        course = str(Course.objects.get().pk)
        self.post("publish", id=rev, price=0)
        self.assertFalse(self.area()["catalog"])
        self.login(self.mod)
        self.post("moderate", kind="course", id=course, approve=True)
        self.login(self.student)
        enrollment = self.post("enroll", id=course)["id"]
        self.post("review", id=enrollment, text="nice", stars=5, status=404)
        self.post("complete", revision=rev, index=0, answer="agua")
        review = self.post("review", id=enrollment, text="nice", stars=5)["id"]
        self.assertEqual(self.area()["catalog"][0]["reviews"], [])
        self.login(self.mod)
        self.post("moderate", kind="review", id=review, approve=True)
        self.assertEqual(len(self.area()["catalog"][0]["reviews"]), 1)

    @override_settings(STRIPE_WEBHOOK_SECRET="test-events")
    def test_verified_webhooks_grant_once_and_refund(self):
        self.login(self.teacher)
        rev = self.lesson()
        self.student.customer = "cus_1"
        self.student.save()
        order = Order.objects.create(
            buyer=self.student,
            revision_id=rev,
            external="cs_1",
            amount=1234,
            currency="eur",
        )
        obj = dict(
            id="cs_1",
            payment_status="paid",
            payment_intent="pi_1",
            customer="cus_1",
            metadata={"order": str(order.pk)},
            currency="eur",
            amount_total=1234,
        )

        def deliver(kind, valid=True):
            ts = str(int(time.time()))
            payload = json.dumps(
                dict(
                    id=kind,
                    type=kind,
                    created=int(ts),
                    livemode=False,
                    data=dict(object=obj),
                )
            ).encode()
            sig = (
                hmac.new(
                    b"test-events", ts.encode() + b"." + payload, hashlib.sha256
                ).hexdigest()
                if valid
                else "no"
            )
            return self.client.post(
                "/api/v1/stripe",
                payload,
                content_type="application/json",
                HTTP_STRIPE_SIGNATURE=f"t={ts},v1={sig}",
            ).status_code

        self.assertEqual(deliver("checkout.session.completed", False), 400)
        self.assertFalse(Enrollment.objects.exists())
        for _ in range(2):
            self.assertEqual(deliver("checkout.session.completed"), 200)
        self.assertEqual(Receipt.objects.count(), 1)
        self.assertFalse(Enrollment.objects.get().revoked)
        obj["refunded"] = True
        self.assertEqual(deliver("charge.refunded"), 200)
        self.assertTrue(Enrollment.objects.get().revoked)

    @patch("study.watchdog.httpx.post")
    def test_budget_and_cached_ai(self, post):
        model = AIModel.objects.create(
            model="sample", provider="default", input_rate=10, output_rate=10
        )
        TaskRoute.objects.filter(pk="exercise").update(mode="custom", primary=model)
        self.post("/start", skill="reading", generate=True, status=400)
        self.post("privacy", ai=True)
        Account.objects.filter(pk=self.student.pk).update(daily_usd=0)
        self.post("budget", value="99")
        self.post("/start", skill="reading", generate=True, status=503)
        self.assertFalse(post.called)
        Account.objects.filter(pk=self.student.pk).update(daily_usd=1)
        post.return_value = httpx.Response(
            200,
            request=httpx.Request("POST", "https://example.org"),
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                dict(
                                    passage="Soy Luz",
                                    prompt="Nombre",
                                    answers=["Luz", "Leo", "Eva"],
                                )
                            )
                        }
                    }
                ]
            },
        )
        for i in range(2):
            self.post("/start", skill="reading", generate=True)
        self.assertEqual(post.call_count, 1)
        self.assertTrue(Generated.objects.exists())
        self.post("privacy", ai=False)
        self.assertFalse(Generated.objects.exists())

    @override_settings(AUDIO_REGION="test", AUDIO_KEY="test", AUDIO_LOCALES=["es-MX"])
    @patch("study.voice.httpx.post")
    def test_pronunciation_requires_audio(self, post):
        self.post("privacy", audio=True, ai=True)
        post.return_value = httpx.Response(
            200,
            request=httpx.Request("POST", "https://example.org"),
            json={"NBest": [dict(Confidence=0.8, FluencyScore=78, Words=[])]},
        )

        def send(content):
            return self.client.post(
                "/api/v1/pronunciation",
                dict(
                    reference="Hola",
                    file=SimpleUploadedFile(
                        "test.wav", content, content_type="audio/wav"
                    ),
                ),
            )

        self.assertEqual(send(b"Hola").status_code, 400)
        self.assertFalse(post.called)
        self.assertEqual(send(voice.sample_wav()).json()["fluency"], 78)
        self.assertEqual(Usage.objects.get().audio_seconds, 1)
        self.post("privacy", audio=False)
        self.assertEqual(send(voice.sample_wav()).status_code, 400)

    def test_support_analytics_and_privacy(self):
        self.post("support", text="PRIVATE MESSAGE")
        self.login(self.outside)
        self.assertFalse(self.area("help")["cases"])
        self.login(self.mod)
        for route in ["metrics", "summary"]:
            r = self.client.get("/api/v1/" + route)
            self.assertEqual(r.status_code, 200)
            self.assertIsNone(r.json()["active"])
            self.assertNotIn("PRIVATE", str(r.content))
        self.assertEqual(Audit.objects.filter(action__startswith="metrics").count(), 2)
        self.login(self.student)
        self.post("erase", confirm="DELETE", current="Example-1234567")
        self.assertFalse(Account.objects.filter(pk=self.student.pk).exists())

    def test_scheduler_dedupe_and_retry(self):
        jobs.schedule()
        before = Job.objects.count()
        jobs.schedule()
        self.assertEqual(Job.objects.count(), before)
        Job.objects.exclude(kind="heartbeat").delete()
        row = Job.objects.create(
            key="retry",
            kind="mail",
            due=timezone.now(),
            payload=dict(account=str(self.student.pk), subject="Example", body="Hello"),
        )
        with patch("study.jobs.send_mail", side_effect=TimeoutError()):
            jobs.run_one()
        row.refresh_from_db()
        self.assertEqual(
            (row.tries, row.state, row.error), (1, "waiting", "TimeoutError")
        )
        self.assertFalse(jobs.run_one())

    @override_settings(AI_MODEL="fixture")
    @patch("study.voice.httpx.stream")
    def test_stream_and_interruption(self, stream):
        self.post("privacy", ai=True, audio=True)
        chat = self.post("/chat", mode="Follow")
        response = stream.return_value.__enter__.return_value
        response.iter_lines.return_value = [
            'data: {"choices":[{"delta":{"content":"Hola."}}]}',
            "data: [DONE]",
        ]

        def open_stream():
            return self.client.post(
                "/api/v1/live", dict(id=chat["id"], message="Hola"), format="json"
            )

        result = open_stream()
        lines = [json.loads(i) for i in result.streaming_content]
        self.assertEqual(lines[0]["delta"], "Hola.")
        self.assertEqual(lines[1]["chat"]["turns"][-1]["text"], "Hola.")
        response.iter_lines.return_value = [
            'data: {"choices":[{"delta":{"content":"Una parte"}}]}'
        ]
        result = open_stream()
        self.assertEqual(
            json.loads(next(iter(result.streaming_content)))["delta"], "Una parte"
        )
        # Interrupt Django’s streaming iterator so the test client runs its normal request cleanup.
        result._iterator.close()
        self.assertEqual(len(Conversation.objects.get().turns), 3)
        self.assertEqual(Usage.objects.filter(failure="interrupted").count(), 1)

    @override_settings(
        FEATURES={"billing": True},
        SITE_URL="https://school.example.org",
        MERCHANT="Example",
        TERMS="Example",
        OPERATOR="Example",
        CONTACT="Example",
        STRIPE_KEY="test-key",
        STRIPE_WEBHOOK_SECRET="test-events",
        CURRENCIES=["eur"],
        COMMISSION_BPS="1500",
    )
    @patch("study.payments.stripe")
    def test_checkout_uses_server_price_and_no_redirect_entitlement(self, stripe):
        self.login(self.teacher)
        rev = self.lesson()
        self.post("publish", id=rev, price=900, currency="eur")
        self.teacher.seller = "acct_123"
        self.teacher.payouts = self.teacher.teacher_verified = True
        self.teacher.save()
        self.login(self.mod)
        course = str(Course.objects.get().pk)
        self.post("moderate", kind="course", id=course, approve=True)
        self.student.customer = "cus_123"
        self.student.save()
        self.login(self.student)
        self.post("checkout", status=403, id=course, version=1, price=1, currency="eur")
        stripe.assert_not_called()
        stripe.return_value = dict(
            id="cs_123", url="https://checkout.stripe.com/example"
        )
        self.post("checkout", id=course, version=1, price=900, currency="eur")
        self.assertEqual(
            stripe.call_args.args[1]["payment_intent_data[application_fee_amount]"], 135
        )
        self.assertFalse(Enrollment.objects.exists())
        self.post(
            "checkout", status=403, id=course, version=1, price=900, currency="eur"
        )

    def test_assessment_and_pack_integrity(self):
        from .assessment import BANK, draw
        from .content import SKILLS, lessons
        from .packs import PACKS
        from .training import VERBS

        self.assertEqual(len(BANK["es"]), 7)
        for lang in PACKS:
            material = lessons(lang)
            self.assertEqual(set(range(7)), {r["level"] for r in material})
            self.assertEqual(len(material), len({r["id"] for r in material}))
            user = User.objects.get(pk=self.student.user_id)
            Account.objects.filter(pk=self.student.pk).update(language=lang)
            for level, variants in enumerate(BANK[lang]):
                for row in variants:
                    self.assertEqual(len(row), 6)
                    self.assertIn("___", row[3])
                    self.assertTrue(all(v.strip() for v in row))
                for skill in SKILLS:
                    q = draw(user, skill, level, False)
                    self.assertTrue(q["answers"])
                    if "choices" in q:
                        self.assertEqual(len(set(q["choices"])), 3)
                        self.assertIn(q["answers"][0], q["passage"])
        for tenses in VERBS.values():
            self.assertEqual([len(x.split()) for x in tenses], [6, 6, 6])

    def test_subscription_entitlements_end_on_cancellation(self):
        from .budget import premium
        from .payments import apply_event

        self.student.customer = "cus_123"
        self.student.save()
        order = Order.objects.create(buyer=self.student, external="cs_123")
        data = {
            "id": "sub_123",
            "status": "active",
            "customer": "cus_123",
            "metadata": {"order": str(order.pk)},
            "items": {
                "data": [
                    {
                        "price": {"id": "price_local"},
                        "current_period_end": int(time.time()) + 600,
                    }
                ]
            },
        }
        with self.settings(PREMIUM_PRICE="price_local"):

            def event(action, stamp):
                apply_event(
                    dict(
                        type="customer.subscription." + action,
                        created=stamp,
                        data=dict(object=data),
                    )
                )

            event("created", 10)
            self.assertTrue(premium(self.student))
            event("deleted", 20)
            event("updated", 15)
            self.assertFalse(premium(self.student))
