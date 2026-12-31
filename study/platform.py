"""Small reusable helpers. No learner or provider payloads in metrics or audit records."""

import hashlib
import time
import uuid

from django.conf import settings
from django.db import DatabaseError, transaction
from django.db.models import F
from django.http import JsonResponse
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, Throttled, ValidationError

from .models import Audit, Job, Metric, Rate


def enabled(key, actor=None):
    value = settings.FEATURES.get(key, False)
    if type(value) is bool:
        return value
    if type(value) is int and actor is not None and 0 <= value <= 100:
        return (
            int(hashlib.sha256(f"{key}/{actor.pk}".encode()).hexdigest(), 16) % 100
            < value
        )
    return False


def require(condition, message="Access denied."):
    if not condition:
        raise PermissionDenied(message)


def string(data, key, size=200, optional=False):
    val = data.get(key, "")
    if (
        not isinstance(val, str)
        or len(val) > size
        or (not val.strip() and not optional)
    ):
        raise ValidationError(f"Check {key} (maximum {size} characters).")
    return val.strip()


def number(data, key, lo, hi):
    val = data.get(key)
    if isinstance(val, str) and val.isascii() and val.isdecimal() and len(val) < 10:
        val = int(val)
    if type(val) != int or not lo <= val <= hi:
        raise ValidationError(f"Check {key}.")
    return val


def uid(data, key="id"):
    try:
        return uuid.UUID(str(data.get(key)))
    except ValueError:
        raise ValidationError("Invalid identifier.") from None


def audit(actor, action, target=""):
    Audit.objects.create(
        actor=actor.pk if actor else None, action=action, target=str(target)[:128]
    )


def enqueue(key, kind, payload=None, due=None):
    return Job.objects.get_or_create(
        key=key,
        defaults=dict(kind=kind, payload=payload or {}, due=due or timezone.now()),
    )[0]


def mail(actor, subject, body, key=None):
    if actor.user.email:
        enqueue(
            key or str(uuid.uuid4()),
            "mail",
            dict(account=str(actor.pk), subject=subject, body=body),
        )


def limit(scope, identity, maximum, seconds=600):
    key = hashlib.sha256(
        f"{scope}:{identity}:{int(time.time()) // seconds}".encode()
    ).hexdigest()
    with transaction.atomic():
        row, _ = Rate.objects.select_for_update().get_or_create(key=key)
        if row.count >= maximum:
            raise Throttled(wait=seconds)
        row.count += 1
        row.save(update_fields=["count"])


class Guard:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        start = time.monotonic()
        trace = uuid.uuid4().hex
        if request.method == "POST" and request.path in (
            "/admin/login/",
            "/api/login",
            "/api/v1/login",
        ):
            try:
                limit("login", request.META.get("REMOTE_ADDR"), 30)
            except Throttled:
                return JsonResponse(
                    {"detail": "Please wait before retrying."}, status=429
                )
        if (
            request.path.startswith("/api/")
            and int(request.META.get("CONTENT_LENGTH") or "0") > 9 * 1024 * 1024
        ):
            return JsonResponse({"detail": "File too large."}, status=413)
        response = self.get_response(request)
        response["X-Request-ID"] = trace
        response["Permissions-Policy"] = "camera=(), microphone=(self), geolocation=()"
        response["Content-Security-Policy"] = (
            "default-src 'self'; base-uri 'none'; frame-ancestors 'none'; object-src 'none'; form-action 'self'; img-src 'self' data:; media-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; script-src 'self'"
        )
        if request.path.startswith("/api/"):
            response["Cache-Control"] = "private, no-store"
            match = request.resolver_match
            route = (match.route if match else "unmatched")[:100]
            ms = int((time.monotonic() - start) * 1000)
            try:
                with transaction.atomic():
                    metric, _ = Metric.objects.get_or_create(
                        route=route, day=timezone.localdate()
                    )
                    Metric.objects.filter(pk=metric.pk).update(
                        calls=F("calls") + 1,
                        failed=F("failed") + int(response.status_code >= 500),
                        elapsed_ms=F("elapsed_ms") + ms,
                    )
            except DatabaseError:
                pass
        return response
