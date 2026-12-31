from decimal import Decimal

from django.conf import settings
from django.db.models import Sum
from django.db.models.functions import Coalesce
from django.utils import timezone

from .models import Order, Profile, Usage


def premium(a):
    return Order.objects.filter(
        buyer=a, revision=None, status="active", ends__gt=timezone.now()
    ).exists()


def allowance(a):
    p, _ = Profile.objects.get_or_create(user=a.user, language="es")
    return min(
        p.daily_limit, settings.PREMIUM_CALLS if premium(a) else settings.FREE_CALLS
    )


def spent(a):
    rows = Usage.objects.filter(user=a.user, created__date=timezone.localdate())
    return rows.aggregate(cost=Sum(Coalesce("estimated_usd", "reserved_usd")))[
        "cost"
    ] or Decimal(0)


def estimate(target, payload):
    # Reserve for the maximum output and an upper estimate for the input.
    if "seconds" in payload:
        return (
            Decimal(str(payload["seconds"])) * target.audio_rate / 60
            if target.audio_rate is not None
            else None
        )
    if "text" in payload:
        return (
            len(payload["text"]) * target.audio_rate / 1000
            if target.audio_rate is not None
            else None
        )
    if target.input_rate is None or target.output_rate is None:
        return None
    size = len((payload["system"] + payload["message"]).encode()) + 128
    return (
        size * target.input_rate
        + (2000 if target.protocol == "responses" else 800) * target.output_rate
    ) / 1_000_000


def ceiling(a):
    limits = [a.daily_usd]
    if a.settings.get("budget"):
        limits.append(Decimal(a.settings["budget"]))
    return min((v for v in limits if v is not None), default=None)
