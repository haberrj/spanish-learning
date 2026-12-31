from django.apps import apps
from django.core.management.base import BaseCommand
from django.db import transaction

from study.fields import PrivateText


class Command(BaseCommand):
    help = "Re-encrypt all sensitive fields using the first configured key"

    def handle(self, **kwargs):
        for model in apps.get_app_config("study").get_models():
            fields = [f.name for f in model._meta.fields if isinstance(f, PrivateText)]
            if not fields:
                continue
            with transaction.atomic():
                for obj in model.objects.select_for_update().iterator():
                    obj.save(update_fields=fields)
            self.stdout.write(model.__name__)
