"""Populate a pristine database at 0002, then exercise the real upgrade."""

import os
import tempfile

import django
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.db.migrations.executor import MigrationExecutor


def verify():
    if connection.introspection.table_names():
        raise SystemExit("Use an empty, disposable database.")
    executor = MigrationExecutor(connection)
    before = [("study", "0002_ai_watchdog")]
    executor.migrate(before)
    call_command("verify_release", before_migrate=True)
    try:
        call_command("verify_release")
    except CommandError as error:
        assert "migrations do not match" in str(error)
    else:
        raise AssertionError("A partially migrated database was accepted")
    historical = executor.loader.project_state(before).apps
    student = historical.get_model("auth", "User").objects.create(username="upgrade")

    def insert(name, **values):
        return historical.get_model("study", name).objects.create(
            user=student, **values
        )

    insert("Profile", xp=95, scores={"writing": 2.4}, preferences={"dialect": "es-PR"})
    insert("Note", kind="saved", text="¡Buenos días!")
    insert(
        "Conversation",
        mode="Lead",
        topic="Practice",
        context={"temporary": True},
        turns=[{"text": "¡Bien!"}],
    )
    insert("Run", mode="quick", sequence=["reading"], current={"skill": "reading"})
    insert(
        "Attempt",
        skill="writing",
        topic="Time",
        level=2,
        prompt="¿Cuándo?",
        answer="Mañana",
        feedback={"score": 1},
        xp=20,
        item="scene-1",
    )
    executor = MigrationExecutor(connection)
    executor.migrate(executor.loader.graph.leaf_nodes())
    call_command("verify_release")
    from study.models import Attempt, Conversation, Note, Profile, Run

    profile = Profile.objects.get()
    assert (
        profile.language == "es"
        and profile.preferences["dialect"] == "es-PR"
        and profile.xp == 95
        and profile.scores == {"writing": 2.4}
    )
    assert Note.objects.get().text == "¡Buenos días!"
    assert Conversation.objects.get(temporary=True).turns == [{"text": "¡Bien!"}]
    assert Run.objects.get().current["skill"] == "reading"
    assert (
        Attempt.objects.get().answer == "Mañana"
        and Attempt.objects.get().feedback == {"score": 1}
    )
    print("Spanish history upgrade passed on", connection.vendor)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"
        os.environ["DATABASE_URL"] = os.environ.get(
            "UPGRADE_TEST_URL", "sqlite:///" + d + "/test.sqlite3"
        )
        django.setup()
        verify()
