import json
from datetime import timedelta
from unittest.mock import patch

import httpx
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from . import learning
from .content import BANK, WORDS, vocabulary
from .models import Attempt, Conversation, Mastery, Note, Profile, Run, Story, Usage
from .voice import sample_wav


@override_settings(
    AI_MODEL="",
    TRANSCRIBE_MODEL="",
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
)
class StudyTests(TestCase):
    def setUp(self):
        # The API throttle cache outlives each rolled-back test user.
        cache.clear()
        self.ana = User.objects.create_user("ana", password="testpassword")
        self.p = Profile.objects.create(user=self.ana)
        self.other = User.objects.create_user("other")
        from .models import Account

        Account.objects.create(user=self.ana, settings={"ai": True, "audio": True})
        self.client = APIClient()
        self.client.force_login(self.ana)

    def post(self, operation, status=200, **body):
        response = self.client.post("/api/" + operation, body, format="json")
        self.assertEqual(response.status_code, status, response.content)
        return response.json()

    def state(self):
        return self.client.get("/api/state").json()

    def answer(self, run, **overrides):
        q = Run.objects.get(pk=run["id"]).current
        data = {
            "position": run["position"],
            "id": run["id"],
            "voice": True,
            "answer": q.get("answers", ["Mi respuesta."])[0],
        }
        return self.post("submit", **{**data, **overrides})

    def test_auth_csrf_admin_and_logout(self):
        c = Client(enforce_csrf_checks=True)
        self.assertIsNone(c.get("/api/state").json()["name"])
        self.assertEqual(c.post("/api/start").status_code, 403)
        self.assertEqual(
            c.post(
                "/api/login", {"username": "ana", "password": "testpassword"}
            ).status_code,
            403,
        )
        self.assertEqual(self.client.get("/admin/").status_code, 302)
        self.ana.is_staff = True
        self.ana.save()
        self.assertEqual(self.client.get("/admin/").status_code, 200)
        self.post("logout")
        self.assertIsNone(self.state()["name"])

    def test_level_test_adapts_and_resumes(self):
        run = self.post("start", mode="full")
        self.assertNotIn("answers", run["current"])
        for i in range(20):
            if i == 4:
                self.assertEqual(run["current"]["level"], 3)
                self.assertEqual(self.state()["resume"], run)
            run = self.answer(run)["run"]
        self.assertTrue(run["finished"])
        self.assertGreaterEqual(run["result"]["level"], 3)
        self.assertIsNone(self.state()["resume"])
        self.assertEqual(self.state()["xp"], 350)
        self.assertEqual(self.state()["count"], 20)
        self.assertEqual(len(self.state()["tests"]), 1)

    def test_checkpoint_semantics(self):
        for mode, length in [
            ("quick", 4),
            ("placement", 12),
            ("skill", 6),
            ("challenge", 12),
        ]:
            run = self.post("start", mode=mode, skill="writing")
            self.assertEqual(run["total"], length)
            self.assertEqual(
                run["current"]["skill"], "writing" if mode == "skill" else "reading"
            )
        self.assertEqual(Run.objects.filter(cancelled=True).count(), 3)
        self.answer(run, assisted=True, status=400)
        self.assertEqual(Attempt.objects.count(), 0)

    def test_attempt_cannot_be_replayed_or_taken_by_other_user(self):
        r = self.post("start", skill="writing")
        self.client.force_login(self.other)
        self.answer(r, status=404)
        self.client.force_login(self.ana)
        self.answer(r)
        self.answer(r, status=400)
        self.assertEqual(self.state()["xp"], 20)
        self.client.force_login(self.other)
        self.assertEqual(self.state()["history"], [])

    def test_feedback_and_review(self):
        r = self.post("start", skill="reading")
        a = self.answer(r, answer="wrong")["feedback"]
        before = self.state()
        self.assertTrue(before["mastery"][0]["ready"])
        self.post("rate", id=a["id"], rating="hard")
        self.assertEqual(self.state()["scores"], before["scores"])
        self.post("rate", id=a["id"], rating="easy", status=400)
        self.assertEqual(self.post("start", skill="reading")["current"]["level"], 1)
        self.assertEqual(self.post("start", skill="listening")["current"]["level"], 2)
        r = self.post("start", skill="reading", topic=a["topic"])
        self.answer(r)
        self.assertFalse(self.state()["mastery"][0]["ready"])

    def test_assisted_exercise_awards_effort_only(self):
        r = self.post("start", skill="listening")
        self.answer(r, assisted=True)
        self.assertEqual(self.state()["scores"], {})
        self.assertEqual(self.state()["xp"], 10)
        self.assertFalse(Mastery.objects.exists())

    def test_vocabulary_alternatives_and_diacritics(self):
        self.assertEqual(len(WORDS), 1017)
        q = vocabulary("en-es", 100, "para")
        self.assertTrue({"por", "para"}.issubset(q["answers"]))
        self.assertNotEqual(learning.normalize("sí"), learning.normalize("si"))
        for row in BANK:
            self.assertNotIn(row["correct"], row["others"])
        r = self.post("start", skill="vocabulary", topic="ser")
        self.assertEqual(self.answer(r, answer="estar")["feedback"]["score"], 1)

    def test_manual_level_and_test_independence(self):
        self.post("preferences", mode="Manual", fixed=5, offsets={"speaking": -1})
        self.assertEqual(self.post("start", skill="speaking")["current"]["level"], 4)
        self.assertEqual(
            self.post("start", skill="speaking", mode="skill")["current"]["level"], 2
        )
        self.post("preferences", speed=10, status=400)
        self.post("preferences", offsets={"reading": 100}, status=400)

    def test_conversation_adjustments(self):
        chat = self.post("chat", mode="Lead")
        level = chat["context"]["level"]
        slower = self.post("chat", id=chat["id"], message="Habla más despacio")
        self.assertLess(slower["context"]["speed"], chat["context"]["speed"])
        self.assertEqual(slower["context"]["level"], level)
        harder = self.post("chat", id=chat["id"], message="This is too easy")
        self.assertEqual(harder["context"]["level"], level + 1)
        self.assertEqual(self.state()["xp"], 0)
        self.client.force_login(self.other)
        self.post("chat", id=chat["id"], status=404)

    def test_temporary_chat_and_news(self):
        for days in (1, 10):
            Story.objects.create(
                title="Noticia",
                url=f"https://example.org/{days}",
                published=timezone.now() - timedelta(days=days),
                summary="Un resumen",
            )
        self.assertEqual(len(self.state()["news"]), 1)
        c = self.post(
            "chat", mode="News", story=self.state()["news"][0]["id"], temporary=True
        )
        self.post("chat", id=c["id"], message="Hola")
        self.assertEqual(self.state()["chats"], [])
        self.assertEqual(self.state()["history"], [])
        self.assertEqual(self.client.get("/api/export").json()["chats"], [])
        self.post("logout")
        self.assertFalse(Conversation.objects.exists())

    @staticmethod
    def output(data):
        return httpx.Response(
            200,
            request=httpx.Request("POST", "https://example.org"),
            json={
                "choices": [{"message": {"content": json.dumps(data)}}],
                "usage": {"total_tokens": 25},
            },
        )

    @override_settings(AI_MODEL="fixture")
    @patch("study.watchdog.httpx.post")
    def test_confirmed_memory_only(self, mock):
        mock.return_value = self.output({"reply": "¡Hola!", "memory": "Likes cooking"})
        chat = self.post("chat", mode="Follow")
        self.post("chat", id=chat["id"], message="Me gusta cocinar.")
        self.assertFalse(Note.objects.exists())
        self.post("preferences", memory=True)
        self.post("chat", id=chat["id"], message="Me gusta cocinar.")
        note = Note.objects.get()
        self.assertFalse(note.confirmed)
        self.assertNotIn(
            note.text, mock.call_args.kwargs["json"]["messages"][1]["content"]
        )
        self.post("note", id=note.id, text=note.text)
        self.post("chat", id=chat["id"], message="¿Y tú?")
        self.assertIn(
            note.text, mock.call_args.kwargs["json"]["messages"][1]["content"]
        )
        self.client.force_login(self.other)
        self.post("note", id=note.id, delete=True, status=404)

    @override_settings(AI_MODEL="fixture")
    @patch("study.watchdog.httpx.post")
    def test_grading_is_bounded_and_retryable(self, mock):
        mock.return_value = self.output(
            {"score": 91, "reliable": True, "explanation": "Bad scale"}
        )
        r = self.post("start", skill="writing", open=True)
        self.answer(r, status=503)
        self.assertFalse(Attempt.objects.exists())
        mock.return_value = self.output(
            {"score": 3, "reliable": True, "explanation": "Check tense."}
        )
        self.assertEqual(self.answer(r)["feedback"]["score"], 0.75)
        self.assertEqual(Usage.objects.count(), 2)
        self.p.daily_limit = 2
        self.p.save(update_fields=["daily_limit"])
        self.post("chat", status=503)
        self.assertEqual(mock.call_count, 2)

    @override_settings(TRANSCRIBE_MODEL="fixture")
    @patch("study.watchdog.httpx.post")
    def test_voice_provider(self, mock):
        mock.return_value = httpx.Response(
            200,
            request=httpx.Request("POST", "https://example.org"),
            json={"text": "Buenos días."},
        )
        upload = SimpleUploadedFile(
            "audio.webm", sample_wav(), content_type="audio/wav"
        )
        res = self.client.post("/api/transcribe", {"file": upload})
        self.assertEqual(res.status_code, 200, res.content)
        self.assertEqual(res.json()["text"], "Buenos días.")

    @override_settings(AI_MODEL="fixture")
    @patch("study.watchdog.httpx.post")
    def test_ai_review_and_held_out_assessments(self, mock):
        mock.return_value = self.output(
            {
                "passage": "Hoy es lunes.",
                "prompt": "¿Qué día es?",
                "answers": ["lunes", "jueves", "domingo"],
                "explanation": "Lunes.",
            }
        )
        r = self.post("start", skill="reading", generate=True, topic="Weekdays")
        self.assertNotIn("answers", r["current"])
        self.assertEqual(self.answer(r, answer="lunes")["feedback"]["score"], 1)
        self.assertFalse(self.state()["scores"])
        self.post("start", mode="quick", generate=True)
        self.assertEqual(mock.call_count, 1)
        mock.return_value = self.output(
            {"passage": "...", "prompt": "?", "answers": ["a", "a", "b"]}
        )
        self.post("start", skill="reading", generate=True, status=503)

    @override_settings(SPEECH_MODEL="fixture")
    @patch("study.watchdog.httpx.post")
    def test_synthesis(self, mock):
        mock.return_value = httpx.Response(
            200,
            request=httpx.Request("POST", "https://example.org"),
            content=b"ID3audio",
        )
        self.assertEqual(self.post("speech", text="Hola")["audio"], "SUQzYXVkaW8=")
        self.post("speech", text="", status=400)
        self.assertEqual(mock.call_count, 1)
