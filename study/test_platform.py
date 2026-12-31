import hashlib
import hmac
import json
import os
import tempfile
import time
import uuid
from datetime import timedelta
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import httpx
import pyotp
from cryptography.fernet import Fernet
from django.contrib.auth.models import Permission, User
from django.core import mail
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.db.migrations.recorder import MigrationRecorder
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from . import jobs, monitor, voice
from .models import (
    Account,
    AIModel,
    Attempt,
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
    Run,
    Slot,
    SubscriptionInvoice,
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

    @override_settings(SPONSOR="Test sponsor", FEATURES={"ads": True})
    def test_signed_consent_version_granularity_withdrawal_and_collection(self):
        def choose(analytics, ads, version=1, status=200):
            return self.post(
                "/cookies", version=version, analytics=analytics, ads=ads, status=status
            )

        def practice(expected):
            run = self.post("/start", skill="reading")
            self.post("/submit", id=run["id"], position=0, answer="Example")
            self.assertEqual(Attempt.objects.latest("id").analytics_version, expected)

        self.assertIsNone(self.state()["cookies"]["choice"])
        practice(0)
        choose(True, True)
        self.assertEqual(self.state()["services"]["sponsor"], "Test sponsor")
        practice(1)
        choose(True, False)
        self.assertEqual(self.state()["services"]["sponsor"], "")
        self.assertEqual(
            self.state()["cookies"]["choice"], {"analytics": True, "ads": False}
        )
        with override_settings(CONSENT_VERSION=2):
            self.assertIsNone(self.state()["cookies"]["choice"])
            choose(True, True, status=400)
            practice(0)
        self.client.cookies["rumbo_choices"] = "invalid"
        self.assertIsNone(self.state()["cookies"]["choice"])
        practice(0)
        choose(False, False)
        self.assertFalse(Attempt.objects.exclude(analytics_version=0).exists())
        choose(True, False)
        self.assertFalse(Attempt.objects.exclude(analytics_version=0).exists())
        self.login(self.outside)
        self.assertIsNone(self.state()["cookies"]["choice"])
        self.assertEqual(self.state()["services"]["sponsor"], "")

    def test_anonymous_cookie_choice_is_signed_and_csrf_protected(self):
        self.client.logout()
        self.assertFalse(self.state()["cookies"]["advertising"])
        self.post("/cookies", version=1, analytics=True, ads=True, status=400)
        self.post("/cookies", version=1, analytics=False, ads=False)
        self.assertEqual(
            self.state()["cookies"]["choice"], dict(analytics=False, ads=False)
        )
        self.assertTrue(self.client.cookies["rumbo_choices"]["httponly"])
        self.assertFalse(Audit.objects.filter(action="allow").exists())
        self.assertEqual(
            APIClient(enforce_csrf_checks=True)
            .post(
                "/api/v1/cookies",
                dict(version=1, analytics=True, ads=False),
                format="json",
            )
            .status_code,
            403,
        )
        self.login(self.student)
        self.post("privacy", analytics=True, status=400)

    def test_api_contracts(self):
        spec = self.client.get("/api/v1/openapi.json").json()
        self.assertIn("/api/v1/do/assign", spec["paths"])
        self.assertIn("/api/v1/summary", spec["paths"])
        paths = spec["paths"]
        ops = [next(iter(item.values()))["operationId"] for item in paths.values()]
        self.assertEqual(len(ops), len(set(ops)))
        self.assertEqual(paths["/api/v1/cookies"]["post"]["security"], [])
        self.assertIn(
            "multipart/form-data",
            paths["/api/v1/transcribe"]["post"]["requestBody"]["content"],
        )
        self.assertEqual(
            paths["/api/v1/do/sync"]["post"]["requestBody"]["content"][
                "application/json"
            ]["schema"]["properties"]["events"]["items"]["properties"]["token"][
                "format"
            ],
            "uuid",
        )
        for url in ("state", "area/classes", "area/training", "area/help", "export"):
            path = "/api/v1/" + url
            shape = paths[path]["get"]["responses"]["200"]["content"][
                "application/json"
            ]["schema"]
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200)
            self.assertTrue(set(shape["required"]) <= response.json().keys(), path)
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

    def test_phrase_decks_and_irregular_forms(self):
        material = self.area("training")
        self.assertIn("diré", material["verbs"]["decir"][3].split())
        self.assertIn("pondríamos", material["verbs"]["poner"][4].split())
        phrases = material["phrases"]
        examples = set()
        for topic, rows in phrases.items():
            lines = []
            for term, sense, es, en in rows:
                self.assertTrue(all(x.strip() for x in (term, sense, es, en)))
                self.assertNotIn(es, examples)
                examples.add(es)
                lines.append(es + "\t" + en)
            text = "\n".join(lines)
            self.assertEqual(
                self.post("import", deck=topic, tsv=text)["added"], len(rows)
            )
            self.assertEqual(self.post("import", deck=topic, tsv=text)["added"], 0)
        self.assertEqual(len(examples), 48)
        self.assertEqual(len(self.area("training")["cards"]), 48)
        self.post("/language", language="he")
        self.assertEqual(
            self.area("training"), {"phrases": {}, "cards": [], "verbs": {}}
        )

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
        self.post("moderate", kind="review", id=review, approve=False)
        self.login(self.student)
        self.assertEqual(
            self.area()["enrolled"][0]["review"], {"id": review, "status": "blocked"}
        )
        self.post("appeal", id=review, text="Please reconsider")
        self.login(self.outside)
        self.post("appeal", id=review, text="not my review", status=403)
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

    @override_settings(AI_MODEL="fixture")
    @patch("study.watchdog.httpx.post")
    def test_teacher_ai_draft_requires_rights_review_and_own_quota(self, post):
        request = dict(band=2, topic="My café", rights=True)
        self.post("draft", status=403, **request)
        self.login(self.teacher)
        self.post("privacy", ai=True)
        self.post("draft", status=403, **{**request, "rights": False})
        self.assertFalse(post.called)
        unit = dict(text="Agua fría", question="¿Qué bebida?", answer="agua", week=1)

        def result(units):
            return httpx.Response(
                200,
                request=httpx.Request("POST", "https://example.org"),
                json={
                    "choices": [
                        {
                            "message": {
                                "content": json.dumps(
                                    dict(
                                        title="Bebidas",
                                        objective="Order a drink",
                                        units=units,
                                    )
                                )
                            }
                        }
                    ]
                },
            )

        post.side_effect = [result([unit, unit]), result([unit])]
        self.post("draft", status=400, **request)
        draft = self.post("draft", **request)
        self.assertEqual(draft["band"], 2)
        self.assertEqual(Usage.objects.filter(user=self.teacher.user).count(), 2)
        self.assertFalse(Course.objects.exists())
        self.post("save", approved=False, rights="Original", status=403, **draft)
        draft["title"] = "Bebidas frías"
        self.post("save", approved=True, rights="Original", **draft)
        self.assertEqual(
            self.area()["courses"][0]["versions"][0]["title"], "Bebidas frías"
        )
        self.assertEqual(Course.objects.get().status, "private")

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

    def test_audio_cues_use_aligned_signal_and_withhold_uncertain_estimates(self):
        import io
        import math
        import struct
        import wave

        from .acoustics import cues

        def tone(freq, gain):
            return b"".join(
                struct.pack(
                    "<h", round(gain * math.sin(2 * math.pi * freq * i / 16000))
                )
                for i in range(3200)
            )

        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setparams((1, 2, 16000, 0, "NONE", ""))
            w.writeframes(
                tone(150, 3000)
                + tone(150, 900)
                + bytes(9600)
                + tone(150, 1500)
                + tone(200, 1500)
            )
        words = [
            dict(
                Word="Hola",
                Offset=0,
                Duration=4000000,
                Syllables=[
                    dict(Offset=0, Duration=2000000),
                    dict(Offset=2000000, Duration=2000000),
                ],
            ),
            dict(Word="Mar", Offset=7000000, Duration=4000000),
        ]
        self.assertEqual(
            cues(buf.getvalue(), words),
            {
                "emphasis": {"word": "Hola", "syllable": 1},
                "pause": {"ms": 300, "before": "Mar"},
                "intonation": "rising",
            },
        )
        self.assertEqual(cues(buf.getvalue(), list(reversed(words))), {})
        self.assertEqual(cues(voice.sample_wav(), words[:1]), {})
        self.assertEqual(cues(buf.getvalue(), [dict(Word="Hola")]), {})

    @patch("study.watchdog.httpx.post")
    def test_fixed_benchmark_is_opt_in_and_metered(self, post):
        from io import StringIO

        self.post("privacy", ai=True)
        self.post("/note", text="PRIVATE NOTE")
        model = AIModel.objects.create(
            model="fixture", provider="default", input_rate=1, output_rate=2
        )

        def run(*extra):
            out = StringIO()
            call_command(
                "benchmark_tutor",
                "--account",
                "student",
                "--models",
                str(model.pk),
                *extra,
                stdout=out,
            )
            return json.loads(out.getvalue())

        self.assertEqual(run()["sent"], 0)
        self.assertFalse(post.called)
        post.side_effect = [
            httpx.Response(
                200,
                request=httpx.Request("POST", "https://example.org"),
                json=dict(
                    choices=[
                        {
                            "message": {
                                "content": json.dumps(
                                    dict(score=n, reliable=True, explanation="ok")
                                )
                            }
                        }
                    ],
                    usage=dict(prompt_tokens=10, completion_tokens=5),
                ),
            )
            for n in (4, 3, 4, 2, 0)
        ]
        data = run("--run")
        self.assertEqual(
            (data["passed"], data["variant_gap"], data["errors"]), (4, 1, 0)
        )
        self.assertAlmostEqual(float(data["estimated_usd"]), 0.0001)
        self.assertNotIn("PRIVATE NOTE", str(post.call_args_list))
        self.assertEqual(Usage.objects.count(), 5)
        self.assertFalse(self.state()["history"])

    def test_private_idea_text_never_enters_moderated_public_summary(self):
        idea = self.post("idea", text="PRIVATE")["id"]
        self.login(self.mod)
        self.post("resolve", id=idea, reply="Suggestion for the community")
        self.login(self.outside)
        self.post("vote", id=idea)
        self.post("vote", id=idea)
        public = self.area("help")
        self.assertEqual(
            public["ideas"],
            [dict(id=idea, reply="Suggestion for the community", count=1)],
        )
        self.assertNotIn("PRIVATE", str(public))

    def test_paired_progress_hides_small_groups_and_excludes_opt_out(self):
        self.login(self.mod)
        for i in range(6):
            a = self.actor(f"learner{i}")
            a.settings = {"analytics": i < 5, "consent_version": 1}
            a.save()
            for band in (1, 2 if i < 5 else 6):
                run = Run.objects.create(
                    user=a.user,
                    sequence=["reading"],
                    mode="skill",
                    finished=True,
                    result={"scores": {"reading": band}},
                )
                Attempt.objects.create(
                    analytics_version=1,
                    user=a.user,
                    run=run,
                    skill="reading",
                    topic="assessment",
                    item="test",
                    level=band,
                    prompt="sample",
                    answer="yes",
                    score=1,
                    xp=10,
                )
            if i == 3:
                self.assertEqual(
                    self.client.get("/api/v1/metrics").json()["progression"], []
                )
        self.assertEqual(
            self.client.get("/api/v1/metrics").json()["progression"],
            [dict(language="es", skill="reading", learners=5, mean_change=1)],
        )
        self.assertNotIn("progression", self.client.get("/api/v1/summary").json())

    @override_settings(STRIPE_WEBHOOK_SECRET="test-events", STRIPE_KEY="")
    def test_renewals_are_counted_once_and_do_not_grant_access(self):
        self.student.customer = "cus_test"
        self.student.save()
        order = Order.objects.create(
            buyer=self.student, subscription="sub_123", status="inactive"
        )
        ts = int(time.time())
        obj = dict(
            id="in_123",
            customer="wrong",
            status="paid",
            amount_paid=500,
            currency="eur",
            status_transitions={"paid_at": ts},
            parent={
                "type": "subscription_details",
                "subscription_details": {"subscription": "sub_123"},
            },
        )

        def deliver(event_id):
            payload = json.dumps(
                dict(
                    id=event_id,
                    type="invoice.paid",
                    created=ts,
                    livemode=False,
                    data=dict(object=obj),
                )
            ).encode()
            sig = hmac.new(
                b"test-events", str(ts).encode() + b"." + payload, hashlib.sha256
            ).hexdigest()
            return self.client.post(
                "/api/v1/stripe",
                payload,
                content_type="application/json",
                HTTP_STRIPE_SIGNATURE=f"t={ts},v1={sig}",
            ).status_code

        self.assertEqual(deliver("a"), 400)
        self.assertEqual(SubscriptionInvoice.objects.count(), 0)
        obj["customer"] = "cus_test"
        self.assertEqual(deliver("a"), 200)
        self.assertEqual(deliver("b"), 200)
        obj.update(id="in_456", subscription="sub_123", parent=None)
        self.assertEqual(deliver("c"), 200)
        order.refresh_from_db()
        self.assertEqual(order.status, "inactive")
        self.assertEqual(len(self.client.get("/api/v1/export").json()["invoices"]), 2)
        self.login(self.mod)
        self.assertEqual(
            self.client.get("/api/v1/summary").json()["subscriptions"],
            [dict(currency="eur", invoices=2, gross_minor=1000)],
        )
        self.assertEqual(
            self.client.get("/api/v1/metrics?language=es").json()["subscriptions"], []
        )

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

    def test_environment_bound_credentials_and_feature_flags(self):
        from config.deployment import flags, source
        from study.platform import enabled

        settings = dict(
            RUMBO_ENV="staging",
            SECRET_KEY=uuid.uuid4().hex,
            DATA_KEYS=Fernet.generate_key().decode(),
            DATABASE_URL="postgresql://test@localhost/test",
        )
        with tempfile.TemporaryDirectory() as root:
            filename = Path(root) / "credentials.json"
            filename.write_text(json.dumps(settings))
            with patch.dict(
                os.environ, {"RUMBO_SECRETS_FILE": str(filename)}, clear=True
            ):
                read = source("staging")
                self.assertEqual(read("DATA_KEYS"), settings["DATA_KEYS"])
                self.assertNotIn("SECRET_KEY", os.environ)
                with self.assertRaisesRegex(ValueError, "different environment"):
                    source("production")
                filename.write_text(json.dumps({**settings, "DEBUG": "1"}))
                with self.assertRaisesRegex(ValueError, "Invalid credential"):
                    source("staging")
                filename.write_text(json.dumps(settings))
                os.environ["SECRET_KEY"] = uuid.uuid4().hex
                with self.assertRaisesRegex(ValueError, "inline"):
                    source("staging")
        for raw in ('{"registration":1}', '{"ads":101}', '{"billing":"false"}', "[]"):
            with self.assertRaises(ValueError):
                flags(raw)
        allowed = []
        for percent in (0, 25, 50, 100):
            with self.settings(FEATURES=flags(json.dumps({"billing": percent}))):
                allowed.append(enabled("billing", self.student))
                self.assertEqual(allowed[-1], enabled("billing", self.student))
                self.assertFalse(enabled("billing"))
        self.assertEqual(allowed, sorted(allowed))
        self.assertEqual((allowed[0], allowed[-1]), (False, True))

    def test_release_refuses_unknown_migrations_and_incorrect_keys(self):
        output = StringIO()
        self.post("/note", text="Private canary note")
        call_command("verify_release", stdout=output)
        self.assertNotIn("Private canary note", output.getvalue())
        with self.settings(DATA_KEYS=[Fernet.generate_key().decode()]):
            with self.assertRaisesRegex(CommandError, "DATA_KEYS"):
                call_command("verify_release", before_migrate=True, stdout=output)
        MigrationRecorder(connection).record_applied("study", "9999_future")
        for before in (True, False):
            with self.assertRaisesRegex(CommandError, "unknown"):
                call_command("verify_release", before_migrate=before, stdout=output)

    def test_health_page_and_ready_signal(self):
        self.client.logout()
        ready = self.client.get("/health/ready")
        self.assertEqual(ready.status_code, 503)
        self.assertEqual(ready.json(), {"database": True, "worker": False})
        self.assertIn("no-store", ready["Cache-Control"])
        html = self.client.get("/health/status", HTTP_ACCEPT="text/html")
        self.assertContains(html, "No recent heartbeat")
        self.assertNotContains(html, "student")
        jobs.schedule()
        self.assertEqual(self.client.get("/health/ready").status_code, 200)
        self.assertContains(
            self.client.get("/health/status", HTTP_ACCEPT="text/html"), "Running"
        )
        Job.objects.filter(kind="heartbeat").update(
            due=timezone.now() - timedelta(minutes=6)
        )
        self.assertEqual(self.client.get("/health/ready").status_code, 503)
        self.assertEqual(self.client.get("/health/live").status_code, 200)
        self.assertEqual(self.client.get("/health/unknown").status_code, 404)

    @patch("study.monitor.notify")
    @patch("study.monitor.httpx.get")
    def test_independent_monitor_probes_alerts_and_recovery(self, get, notify):
        url = "https://studio.example.org"
        get.return_value = httpx.Response(503, json={"database": True, "worker": False})
        problem = monitor.probe(url)
        self.assertEqual(problem, "worker heartbeat missing")
        self.assertFalse(get.call_args.kwargs["follow_redirects"])
        get.return_value = httpx.Response(
            503, json={"database": False, "worker": False}
        )
        self.assertEqual(monitor.probe(url), "database unavailable")
        get.return_value = httpx.Response(200, content=b"unrelated page")
        self.assertEqual(monitor.probe(url), "readiness endpoint unavailable")
        get.side_effect = httpx.TimeoutException("provider details")
        self.assertEqual(monitor.probe(url), "readiness endpoint unavailable")
        get.side_effect = None
        get.return_value = httpx.Response(200, json={"database": True, "worker": True})
        self.assertEqual(monitor.probe(url), "ready")
        m = monitor.Monitor()
        m.observe(problem, 0)
        m.observe("ready", 60)
        m.observe(problem, 120)
        notify.assert_not_called()
        m.observe(problem, 180)
        m.observe(problem, 240)
        notify.assert_called_once_with(problem)
        m.observe(problem, 3780)
        self.assertEqual(notify.call_count, 2)
        m.observe("ready", 3840)
        m.observe("ready", 3900)
        self.assertEqual(notify.call_count, 3)
        notify.assert_called_with("ready")

    @override_settings(REQUEST_TRACING=True)
    def test_trace_keeps_only_route_template_and_timing(self):
        from .platform import request_trace

        with self.assertLogs("rumbo.trace", level="INFO") as logs:
            response = self.client.get(
                "/api/v1/area/help?private=SECRET", HTTP_X_REQUEST_ID="EXTERNAL"
            )
        record = json.loads(logs.records[0].getMessage())
        self.assertEqual(
            set(record), {"span", "trace", "route", "ms", "status", "streaming"}
        )
        self.assertEqual(record["trace"], response["X-Request-ID"])
        self.assertEqual(record["route"], "api/v1/area/<slug:section>")
        self.assertNotIn("SECRET", str(record))
        self.assertNotIn("EXTERNAL", str(record))
        self.assertIsNone(request_trace.get())

    @override_settings(ALERT_EMAIL="ops@example.org")
    def test_operational_alerts_are_deduplicated_and_redacted(self):
        from .watchdog import reserve

        self.post("privacy", ai=True, audio=True)
        self.post("budget", value="1")
        target = AIModel(model="local", provider="default", audio_rate=1)
        for seconds in (48, 1):
            reserve(
                self.student.user,
                "transcription",
                target,
                "primary",
                uuid.uuid4(),
                needs_review=False,
                payload={"seconds": seconds},
            )
        alerts = Job.objects.filter(kind="alert")
        self.assertEqual(alerts.count(), 1)
        self.assertEqual(alerts.get().payload, {"reason": "AI budget at 80%"})
        checker = Job(kind="check", payload={})
        for i in range(5):
            Usage.objects.create(
                user=self.student.user,
                model="private-model",
                purpose="speech",
                failure="connection",
            )
        jobs.execute(checker)
        jobs.execute(checker)
        self.assertEqual(alerts.count(), 2)
        for job in alerts:
            jobs.execute(job)
        self.assertEqual(len(mail.outbox), 2)
        for message in mail.outbox:
            self.assertEqual(message.to, ["ops@example.org"])
            self.assertNotIn("student", message.body)
            self.assertNotIn("private-model", message.body)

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

    @patch("study.voice.httpx.stream")
    def test_voice_responses_fallback_usage_and_refusal(self, stream):
        self.post("privacy", ai=True, audio=True)
        primary = AIModel.objects.create(
            model="first", provider="default", protocol="chat"
        )
        fallback = AIModel.objects.create(
            model="second", provider="default", protocol="responses"
        )
        TaskRoute.objects.filter(pk="conversation").update(
            mode="custom", primary=primary, fallback=fallback
        )
        chat = self.post("/chat", mode="Follow")

        def turn():
            response = self.client.post(
                "/api/v1/live", dict(id=chat["id"], message="Hola"), format="json"
            )
            return [json.loads(chunk) for chunk in response.streaming_content]

        fake = stream.return_value.__enter__.return_value
        fake.iter_lines.side_effect = [
            [],
            [
                'data: {"type":"response.output_text.delta","delta":"Hola."}',
                'data: {"type":"response.completed","response":{"status":"completed","usage":{"total_tokens":25}}}',
            ],
            ['data: {"type":"response.refusal.delta","delta":"Refusal"}'],
        ]
        lines = turn()
        self.assertEqual(lines[-1]["chat"]["turns"][-1]["text"], "Hola.")
        self.assertEqual(Usage.objects.get(role="fallback").tokens, 25)
        self.assertTrue(stream.call_args.kwargs["json"]["stream"])
        self.assertFalse(stream.call_args.kwargs["json"]["store"])
        self.assertNotIn("text", stream.call_args.kwargs["json"])
        TaskRoute.objects.filter(pk="conversation").update(
            primary=fallback, fallback=primary
        )
        self.assertIn("error", turn()[-1])
        self.assertEqual(stream.call_count, 3)
        self.assertEqual(len(Conversation.objects.get().turns), 3)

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

        with (
            self.settings(REQUEST_TRACING=True),
            self.assertLogs("rumbo.trace", level="INFO") as logs,
        ):
            result = open_stream()
            lines = [json.loads(i) for i in result.streaming_content]
        spans = [json.loads(record.getMessage()) for record in logs.records]
        self.assertEqual({r["trace"] for r in spans}, {result["X-Request-ID"]})
        self.assertEqual({r["span"] for r in spans}, {"http", "provider"})
        self.assertNotIn("Hola", str(spans))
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
            self.assertEqual([len(x.split()) for x in tenses], [6, 6, 6, 6, 6])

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
