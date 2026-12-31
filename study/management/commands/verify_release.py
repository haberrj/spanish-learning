"""Check forward and code-only rollback candidates without writing to the database."""

from cryptography.fernet import InvalidToken
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from study.models import Account, Note, Profile


class Command(BaseCommand):
    help = "Check migration compatibility and read encrypted samples with the configured keys"

    def add_arguments(self, parser):
        parser.add_argument(
            "--before-migrate",
            action="store_true",
            help="Allow pending forward migrations",
        )

    def handle(self, before_migrate, **kwargs):
        executor = MigrationExecutor(connection)
        loader = executor.loader
        loader.check_consistent_history(connection)
        applied = set(loader.applied_migrations)
        unknown = {
            name
            for app, name in applied - set(loader.disk_migrations)
            if app == "study"
        }
        if unknown:
            raise CommandError(
                "Database contains study migrations unknown to this release. Stop and review the restore plan."
            )
        pending = executor.migration_plan(loader.graph.leaf_nodes())
        if any(backwards for _, backwards in pending) or (
            pending and not before_migrate
        ):
            raise CommandError("Database migrations do not match this release.")
        if ("study", "0004_protect_history") in applied:
            # Read a few real ciphertexts without displaying or exporting their contents.
            try:
                for model, field in (
                    (Profile, "preferences"),
                    (Note, "text"),
                    (Account, "mfa"),
                ):
                    list(model.objects.order_by("pk").values_list(field, flat=True)[:3])
            except (InvalidToken, ValueError):
                raise CommandError(
                    "Encrypted samples cannot be read. Verify DATA_KEYS before proceeding."
                ) from None
        self.stdout.write(
            f"Release checks passed with {len(pending)} pending migrations."
        )
