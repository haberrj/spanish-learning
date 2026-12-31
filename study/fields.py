"""Authenticated encryption for fields that do not need DB-side filtering."""

import base64
import hashlib
import json

from cryptography.fernet import Fernet, MultiFernet
from django.conf import settings
from django.db import models


def ring():
    keys = settings.DATA_KEYS or [
        base64.urlsafe_b64encode(
            hashlib.sha256(("rumbo-dev:" + settings.SECRET_KEY).encode()).digest()
        )
    ]
    return MultiFernet([Fernet(key) for key in keys])


class PrivateText(models.TextField):
    def get_prep_value(self, value):
        if value is not None:
            return (
                ring().encrypt(json.dumps(value, ensure_ascii=False).encode()).decode()
            )

    def from_db_value(self, value, expression, connection):
        if value is not None:
            return json.loads(ring().decrypt(value.encode()))
