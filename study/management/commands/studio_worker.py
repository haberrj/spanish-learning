import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from study.jobs import run_one, schedule


class Command(BaseCommand):
    help = "Run the persistent scheduler and email worker"

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true")

    def handle(self, once, **kwargs):
        while True:
            close_old_connections()
            schedule()
            for _ in range(50):
                if not run_one():
                    break
            if once:
                return
            time.sleep(20)
