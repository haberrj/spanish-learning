"""Small DB-backed scheduler with idempotent time buckets and recoverable leases."""

from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.core.management import call_command
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from .models import (
    Account,
    Attempt,
    Audit,
    Conversation,
    Generated,
    Job,
    Metric,
    Rate,
    Slot,
    SyncEvent,
    Usage,
)
from .platform import enqueue


def schedule():
    now = timezone.localtime()
    Job.objects.update_or_create(
        key="heartbeat", defaults=dict(kind="heartbeat", due=now, state="done")
    )
    if settings.NEWS_FEEDS:
        enqueue("feeds-" + now.strftime("%Y%m%d%H"), "feeds")
    enqueue("cleanup-" + str(now.date()), "cleanup")
    enqueue("check-" + now.strftime("%Y%m%d%H") + str(now.minute // 10), "check")
    if now.hour >= 9:
        for a in Account.objects.filter(verified=True).iterator():
            for kind in ("reminders", "weekly"):
                if a.settings.get(kind) and (kind != "weekly" or not now.weekday()):
                    enqueue(
                        f"{kind}-{a.pk}-{now.date()}", kind, dict(account=str(a.pk))
                    )


def execute(job):
    payload = job.payload
    now = timezone.now()
    kind = job.kind
    if kind == "cleanup":
        Conversation.objects.filter(
            temporary=True, updated__lt=now - timedelta(hours=24)
        ).delete()
        Generated.objects.filter(created__lt=now - timedelta(hours=6)).delete()
        Rate.objects.filter(created__lt=now - timedelta(days=2)).delete()
        SyncEvent.objects.filter(created__lt=now - timedelta(days=90)).delete()
        Audit.objects.filter(created__lt=now - timedelta(days=365)).delete()
        Usage.objects.filter(created__lt=now - timedelta(days=90)).delete()
        Metric.objects.filter(
            day__lt=timezone.localdate() - timedelta(days=365)
        ).delete()
        Job.objects.filter(
            state__in=("done", "failed"), created__lt=now - timedelta(days=30)
        ).delete()
        return
    if kind == "feeds":
        call_command("refresh_news")
        return
    if kind == "check":
        since = now - timedelta(minutes=10)
        if (
            Usage.objects.filter(created__gte=since, success=False)
            .exclude(failure="pending")
            .count()
            >= 5
            or Job.objects.filter(state="failed", created__gte=now - timedelta(days=1))
            .exclude(kind="alert")
            .exists()
        ):
            enqueue(
                "failures-" + now.strftime("%Y%m%d%H"),
                "alert",
                dict(reason="Check failed jobs and AI routes"),
            )
        return
    if kind == "alert":
        if not settings.ALERT_EMAIL:
            raise RuntimeError("Alert destination unavailable")
        if (
            send_mail(
                "Rumbo operations", payload["reason"], None, [settings.ALERT_EMAIL]
            )
            != 1
        ):
            raise RuntimeError("Alert delivery failed")
        return
    if kind == "meeting":
        slot = Slot.objects.filter(
            pk=payload["slot"],
            room_key=payload["key"],
            member__status="active",
            cancelled=False,
            start__gt=now,
        ).first()
        if slot:
            for a in (slot.member.student, slot.room.teacher):
                if a.verified and a.settings.get("reminders"):
                    enqueue(
                        f"meeting-mail-{slot.room_key}-{a.pk}",
                        "mail",
                        dict(
                            account=str(a.pk),
                            subject="Upcoming lesson",
                            body="Open Classes to join your upcoming lesson.",
                            consent="reminders",
                            slot=str(slot.room_key),
                        ),
                    )
        return
    a = Account.objects.select_related("user").filter(pk=payload["account"]).first()
    if not a or not a.user.email:
        return
    if kind == "mail":
        if payload.get("consent") and not a.settings.get(payload["consent"]):
            return
        if (
            payload.get("slot")
            and not Slot.objects.filter(
                room_key=payload["slot"], member__status="active", start__gt=now
            ).exists()
        ):
            return
        subject, body = payload["subject"], payload["body"]
    elif kind in ("reminders", "weekly"):
        if not a.verified or not a.settings.get(kind):
            return
        rows = Attempt.objects.filter(user=a.user, language=a.language)
        if kind == "weekly":
            week = rows.filter(created__gte=now - timedelta(days=7))
            subject = "Your week in Rumbo"
            body = f"You completed {week.count()} activities and earned {week.aggregate(xp=Sum('xp'))['xp'] or 0} XP."
        else:
            if rows.filter(created__date=timezone.localdate()).exists():
                return
            subject = "Your study plan"
            body = "Your next practice session is ready whenever you are."
        body += "\nManage reminders in Settings at " + settings.SITE_URL
    else:
        raise ValueError()
    if send_mail(subject, body, None, [a.user.email]) != 1:
        raise RuntimeError()


def run_one():
    now = timezone.now()
    with transaction.atomic():
        job = (
            Job.objects.select_for_update(skip_locked=True)
            .filter(state__in=("waiting", "leased"), due__lte=now)
            .order_by("due")
            .first()
        )
        if not job:
            return False
        job.state = "leased"
        job.tries += 1
        job.due = now + timedelta(minutes=10)
        job.save()
    try:
        execute(job)
        job.state = "done"
        job.payload = {}
        job.error = ""
    except Exception as error:
        job.error = type(error).__name__[:80]
        job.state = "failed" if job.tries >= 5 else "waiting"
        job.due = timezone.now() + timedelta(seconds=30 * 2**job.tries)
        if job.state == "failed":
            job.payload = {}
    job.save()
    return True
