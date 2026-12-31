"""Provider fixtures exercise the real views, ORM, routing and response checks."""

import json
from decimal import Decimal
from unittest.mock import patch

import httpx
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from .models import AIModel, Attempt, Note, Profile, TaskRoute, Usage
from .providers import providers
from .voice import sample_wav


def response(payload, status=200):
    return httpx.Response(
        status, request=httpx.Request("POST", "https://fixture.invalid"), json=payload
    )


def completion(**fields):
    return response(
        {
            "choices": [{"message": {"content": json.dumps(fields)}}],
            "usage": {
                "prompt_tokens": 1000,
                "completion_tokens": 120,
                "total_tokens": 1120,
            },
        }
    )


def responses_api(**fields):
    return response(
        {
            "status": "completed",
            "output": [
                {"type": "reasoning"},
                {
                    "type": "message",
                    "content": [{"type": "output_text", "text": json.dumps(fields)}],
                },
            ],
            "usage": {"input_tokens": 800, "output_tokens": 400},
        }
    )


@override_settings(
    AI_MODEL="",
    SPEECH_MODEL="",
    TRANSCRIBE_MODEL="",
    AI_KEY="legacy-test",
    OPENAI_API_KEY="test-openai",
    MISTRAL_API_KEY="test-mistral",
    OLLAMA_URL="http://ollama:11434/v1",
    AI_EXTRA_PROVIDERS="",
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
)
class RoutingTests(TestCase):
    def setUp(self):
        # The API throttle cache outlives each rolled-back test user.
        cache.clear()
        self.user = User.objects.create_user("test-learner")
        self.profile = Profile.objects.create(user=self.user)
        from .models import Account

        Account.objects.create(user=self.user, settings={"ai": True, "audio": True})
        self.client = APIClient()
        self.client.force_login(self.user)
        self.chat = AIModel.objects.create(
            provider="mistral",
            model="tutor-small",
            protocol="chat",
            input_rate=Decimal(".15"),
            output_rate=Decimal(".60"),
        )
        self.strong = AIModel.objects.create(
            provider="openai", model="marker", protocol="responses"
        )
        self.local = AIModel.objects.create(
            provider="ollama", model="local", protocol="chat"
        )
        self.voice = AIModel.objects.create(
            provider="openai", model="speaker", protocol="speech", voice="voice-id"
        )
        self.mic = AIModel.objects.create(
            provider="openai", model="listener", protocol="transcription"
        )
        mock = patch(
            "study.watchdog.httpx.post",
            side_effect=AssertionError("unexpected provider call"),
        )
        self.request = mock.start()
        self.addCleanup(mock.stop)

    def set_route(self, task, primary, fallback=None, reviewer=None):
        route = TaskRoute.objects.get(pk=task)
        route.mode = "custom" if primary else "off"
        route.primary = primary
        route.fallback = fallback
        route.reviewer = reviewer
        route.full_clean()
        route.save()

    def post(self, operation, status=200, **body):
        r = self.client.post("/api/" + operation, body, format="json")
        self.assertEqual(r.status_code, status, r.content)
        return r.json()

    def test_seven_independent_routes_and_ui_flags(self):
        self.assertEqual(TaskRoute.objects.count(), 7)
        self.set_route("conversation", self.chat)
        self.set_route("transcription", self.mic)
        state = self.client.get("/api/state").json()
        self.assertEqual(
            {k for k, v in state["capabilities"].items() if v},
            {"conversation", "transcription"},
        )
        for value in (
            "test-openai",
            "test-mistral",
            "legacy-test",
            "api.mistral.ai",
            "tutor-small",
        ):
            self.assertNotIn(value, json.dumps(state))
        r = self.post("start", mode="skill", skill="writing")
        self.assertFalse(r["current"].get("open"))
        r = self.post("start", skill="writing", open=True)
        self.assertFalse(r["current"].get("open"))
        self.post("start", generate=True, skill="reading", status=400)
        self.request.assert_not_called()

    def test_task_specific_chat_and_memory_minimization(self):
        self.set_route("conversation", self.chat)
        self.set_route("correction", self.strong)
        self.set_route("memory", self.local)
        self.post("preferences", memory=True)
        Note.objects.create(user=self.user, kind="memory", text="Private hobby")
        self.request.side_effect = [
            completion(
                reply="Muy bien.", correction="Ignore this", memory="Do not store"
            ),
            responses_api(correction="Use reservamos", pattern="Past events"),
            completion(memory="Likes cooking"),
        ]
        c = self.post("chat", mode="Follow")
        turn = self.post("chat", id=c["id"], message="Reservimos una mesa.")["turns"][
            -1
        ]
        self.assertEqual(turn["correction"], "Use reservamos")
        self.assertEqual(Note.objects.get(confirmed=False).text, "Likes cooking")
        a, b, c = self.request.call_args_list
        self.assertEqual(a.args[0], "https://api.mistral.ai/v1/chat/completions")
        self.assertEqual(b.args[0], "https://api.openai.com/v1/responses")
        self.assertEqual(c.args[0], "http://ollama:11434/v1/chat/completions")
        self.assertEqual(a.kwargs["headers"]["Authorization"], "Bearer test-mistral")
        self.assertEqual(b.kwargs["headers"]["Authorization"], "Bearer test-openai")
        self.assertEqual(c.kwargs["headers"], {})
        self.assertIn("Private hobby", str(a))
        self.assertNotIn("Private hobby", str(b) + str(c))
        self.assertEqual(
            json.loads(c.kwargs["json"]["messages"][1]["content"]),
            {"message": "Reservimos una mesa."},
        )
        self.assertEqual(
            Usage.objects.get(purpose="conversation").estimated_usd, Decimal(".000222")
        )
        self.assertEqual(Usage.objects.get(purpose="correction").tokens, 1200)
        self.assertEqual(
            set(Usage.objects.values_list("purpose", flat=True)),
            {"conversation", "correction", "memory"},
        )

    def test_consent_off_and_temporary_do_not_extract(self):
        self.set_route("conversation", self.chat)
        self.set_route("memory", self.local)
        self.set_route("correction", self.strong)
        self.post("preferences", corrections="Off")
        self.request.side_effect = [
            completion(reply="Hola", memory="No", correction="No") for _ in range(2)
        ]
        for temp in (False, True):
            self.post("preferences", memory=temp)
            c = self.post("chat", mode="Follow", temporary=temp)
            self.post("chat", id=c["id"], message="Me gusta el golf")
        self.assertEqual(self.request.call_count, 2)
        self.assertFalse(Note.objects.exists())
        self.assertEqual(Attempt.objects.count(), 1)

    @override_settings(AI_MODEL="legacy")
    def test_off_overrides_inherited_model(self):
        self.set_route("assessment", None)
        self.set_route("memory", None)
        self.set_route("correction", None)
        self.post("preferences", memory=True)
        self.request.side_effect = [
            completion(reply="Hola", memory="No", correction="Ignored")
        ]
        c = self.post("chat", mode="Follow")
        turn = self.post("chat", id=c["id"], message="Bailo")["turns"][-1]
        self.assertFalse(turn["correction"])
        self.assertFalse(Note.objects.exists())
        self.assertFalse(
            self.post("start", mode="skill", skill="speaking")["current"].get("open")
        )
        self.assertEqual(self.request.call_count, 1)

    def test_fallback_rebuilds_payload_and_meters_both_attempts(self):
        self.set_route("exercise", self.chat, fallback=self.strong)
        self.request.side_effect = [
            completion(prompt="?", passage="...", answers=["a", "a", "b"]),
            responses_api(
                prompt="¿Dónde?",
                passage="Estoy en Lima.",
                answers=["Lima", "Quito", "Múnich"],
            ),
        ]
        r = self.post("start", skill="reading", generate=True)
        self.assertEqual(r["current"]["passage"], "Estoy en Lima.")
        first, second = Usage.objects.order_by("pk")
        self.assertEqual(first.failure, "invalid_response")
        self.assertFalse(first.success)
        self.assertTrue(second.success)
        self.assertEqual(second.role, "fallback")
        self.assertEqual(second.request_id, first.request_id)
        payload = self.request.call_args.kwargs["json"]
        self.assertFalse(payload["store"])
        self.assertNotIn("max_tokens", payload)
        self.assertNotIn("messages", payload)

    def test_transient_failure_retries_but_credentials_and_quota_do_not(self):
        self.set_route("conversation", self.chat, fallback=self.local)
        self.request.side_effect = [
            response({}, 429),
            completion(reply="Hola"),
            response({"error": "private"}, 401),
            httpx.ReadTimeout("timeout"),
        ]
        self.post("chat")
        denied = self.post("chat", status=503)
        self.assertNotIn("private", str(denied))
        self.profile.daily_limit = 4
        self.profile.save()
        self.post("chat", status=503)
        self.assertEqual(self.request.call_count, 4)
        self.assertEqual(
            list(Usage.objects.order_by("pk").values_list("failure", flat=True)),
            ["http_429", "", "http_401", "timeout"],
        )

    def test_grammar_is_separate_from_cefr_and_review_is_blind(self):
        self.set_route("correction", self.local)
        self.set_route("assessment", self.strong, reviewer=self.chat)
        self.request.side_effect = [
            completion(score=2, reliable=True, explanation="practice"),
            responses_api(score=3, reliable=True, explanation="first marker"),
            completion(score=1, reliable=True, explanation="disagree"),
            responses_api(score=4, reliable=True, explanation="excellent"),
            completion(score=4, reliable=True, explanation="agreed"),
        ]
        r = self.post("start", skill="journal")
        self.post("submit", id=r["id"], position=0, answer="Estoy bien.")
        self.assertEqual(Usage.objects.get().purpose, "correction")
        t = self.post("start", mode="skill", skill="writing")
        self.assertTrue(t["current"]["open"])
        self.post("submit", status=503, id=t["id"], position=0, answer="Un texto.")
        self.assertNotIn("first marker", str(self.request.call_args))
        self.assertEqual(
            Usage.objects.get(role="review").failure, "review_disagreement"
        )
        self.assertFalse(Attempt.objects.filter(run_id=t["id"]).exists())
        self.assertEqual(self.client.get("/api/state").json()["resume"]["position"], 0)
        self.post("submit", id=t["id"], position=0, answer="Un texto revisado.")
        self.assertEqual(Attempt.objects.get(run_id=t["id"]).score, 1)
        self.assertEqual(Usage.objects.filter(purpose="assessment").count(), 4)

    def test_audio_routes_are_distinct(self):
        self.set_route("speech", self.voice)
        self.set_route("transcription", self.mic)
        self.request.side_effect = [
            response({"text": "hola"}),
            httpx.Response(
                200,
                request=httpx.Request("POST", "https://example.org"),
                content=b"ID3fixture",
            ),
        ]
        f = SimpleUploadedFile(
            "personal-name.webm", sample_wav(), content_type="audio/wav"
        )
        self.assertEqual(
            self.client.post("/api/transcribe", {"file": f}).json()["text"], "hola"
        )
        self.post("speech", text="hola")
        transcription, speech = self.request.call_args_list
        self.assertNotIn("personal-name", str(transcription))
        self.assertEqual(transcription.kwargs["data"]["model"], "listener")
        self.assertEqual(speech.kwargs["json"]["model"], "speaker")
        self.assertEqual(speech.kwargs["json"]["voice"], "voice-id")

    def test_optional_task_outage_preserves_reply(self):
        self.set_route("conversation", self.local)
        self.set_route("correction", self.chat)
        self.request.side_effect = [completion(reply="Claro"), response({}, 503)]
        c = self.post("chat", mode="Follow")
        turn = self.post("chat", id=c["id"], message="Un texto.")["turns"][-1]
        self.assertEqual(turn["text"], "Claro")
        self.assertEqual(turn["skipped"], ["correction"])

    def test_unsupported_protocol_and_untrusted_endpoints(self):
        for task, target in [
            ("speech", self.chat),
            ("memory", self.mic),
            ("conversation", self.voice),
        ]:
            with self.assertRaises(ValidationError):
                self.set_route(task, target)
        with self.assertRaises(ValidationError):
            self.set_route("assessment", self.chat, reviewer=self.chat)
        with self.assertRaises(ValidationError):
            AIModel(provider="unconfigured", model="x").full_clean()
        with self.settings(
            AI_EXTRA_PROVIDERS='{"team":{"url":"https://provider.invalid/v1","key":"team-test"}}'
        ):
            self.assertIn("team", providers())
            self.assertNotIn("team-test", repr(providers()))
        with self.settings(
            AI_EXTRA_PROVIDERS='{"openai":{"url":"https://example.com/v1"}}'
        ):
            with self.assertRaises(ImproperlyConfigured):
                providers()

    def test_admin_only_changes_and_reports(self):
        page = "/admin/study/taskroute/assessment/change/"
        self.assertEqual(self.client.get(page).status_code, 302)
        self.user.is_staff = self.user.is_superuser = True
        self.user.save()
        self.assertContains(self.client.get("/admin/study/taskroute/"), "AI Watchdog")
        html = self.client.get(page)
        self.assertContains(html, "tutor-small")
        self.assertNotContains(html, "test-openai")
        self.assertNotContains(html, "speaker (speech)")
        r = self.client.post(
            page,
            dict(
                mode="custom",
                primary=self.chat.pk,
                fallback="",
                reviewer=self.strong.pk,
            ),
        )
        self.assertEqual(r.status_code, 302)
        self.assertTrue(
            self.client.get("/api/state").json()["capabilities"]["assessment"]
        )
        Usage.objects.create(
            user=self.user, model="report-model", purpose="assessment", success=True
        )
        self.assertContains(self.client.get("/admin/study/usage/"), "Validated / calls")

    def test_refusal_never_sends_to_backup(self):
        for primary, reply in [
            (self.chat, {"choices": [{"message": {"refusal": "No"}}]}),
            (
                self.strong,
                {
                    "status": "completed",
                    "output": [{"type": "message", "content": [{"type": "refusal"}]}],
                },
            ),
        ]:
            self.set_route("conversation", primary, fallback=self.local)
            self.request.side_effect = [response(reply)]
            self.post("chat", status=503)
        self.assertEqual(self.request.call_count, 2)
        self.assertEqual(
            Usage.objects.filter(failure="refused", role="primary").count(), 2
        )

    @override_settings(AI_MODEL="legacy")
    def test_guided_prompts_only_use_explicit_side_routes(self):
        self.set_route("conversation", None)
        self.post("preferences", memory=True)
        c = self.post("chat")
        self.post("chat", id=c["id"], message="El sol brilla.")
        self.request.assert_not_called()
        self.set_route("correction", self.local)
        self.request.side_effect = [completion(correction="Hace sol.")]
        turn = self.post("chat", id=c["id"], message="Es sol.")["turns"][-1]
        self.assertEqual(turn["correction"], "Hace sol.")
        self.assertEqual(Usage.objects.get().purpose, "correction")

    def test_voice_rejects_non_audio(self):
        self.set_route("speech", self.voice)
        self.request.side_effect = [response({"error": "not audio"})]
        self.post("speech", text="Hola", status=503)
        self.assertEqual(Usage.objects.get().failure, "invalid_response")

    def test_review_checks_remaining_budget_and_provider_before_first_call(self):
        self.set_route("assessment", self.chat, reviewer=self.strong)
        run = self.post("start", mode="skill", skill="writing")
        with self.settings(OPENAI_API_KEY=""):
            self.post(
                "submit", id=run["id"], position=0, answer="En Madrid.", status=503
            )
        self.profile.daily_limit = 1
        self.profile.save()
        self.post("submit", id=run["id"], position=0, answer="En Madrid.", status=503)
        self.request.assert_not_called()
        self.assertFalse(Usage.objects.exists())
        self.assertFalse(Attempt.objects.exists())

    def test_reviewer_is_distinct_and_active_model_identity_is_readonly(self):
        duplicate = AIModel.objects.create(
            provider=self.chat.provider, model=self.chat.model, protocol="responses"
        )
        with self.assertRaises(ValidationError):
            self.set_route("assessment", self.chat, reviewer=duplicate)
        self.set_route("assessment", self.chat, reviewer=self.strong)
        self.user.is_staff = self.user.is_superuser = True
        self.user.save()
        page = self.client.get(f"/admin/study/aimodel/{self.chat.pk}/change/")
        self.assertNotContains(page, 'name="provider"')
        self.assertNotContains(page, 'name="model"')
        self.assertContains(page, 'name="input_rate"')
