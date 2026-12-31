from collections import defaultdict
from datetime import datetime, time, timedelta

from django.conf import settings
from django.db import connection
from django.db.models import Avg, Count, Q, Sum
from django.db.models.functions import TruncMonth
from django.http import Http404, JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views.decorators.cache import never_cache
from rest_framework.decorators import api_view
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from .models import (
    Account,
    Attempt,
    Course,
    Enrollment,
    Job,
    Metric,
    Order,
    Review,
    SubscriptionInvoice,
    Usage,
)
from .packs import PACKS, account
from .platform import audit, require


def worker_ok():
    return Job.objects.filter(
        kind="heartbeat", due__gte=timezone.now() - timedelta(minutes=5)
    ).exists()


@never_cache
def health(request, check):
    if check == "live":
        return JsonResponse({"live": True})
    if check not in ("ready", "status"):
        raise Http404
    try:
        connection.ensure_connection()
        components = {"database": True, "worker": worker_ok()}
    except Exception:
        components = {"database": False, "worker": False}
    ready = all(components.values())
    if check == "status" and "text/html" in request.headers.get("Accept", ""):
        return render(
            request,
            "status.html",
            {**components, "ready": ready, "checked": timezone.now()},
        )
    return JsonResponse(
        components,
        status=200 if ready or (check == "status" and components["database"]) else 503,
    )


def reliability(rows):
    # Split halves per test with at least four scored observations, adjusted for test length.
    from statistics import StatisticsError, correlation, mean

    groups = {}
    for run, value in (
        rows.filter(run__finished=True, score__isnull=False)
        .exclude(run__mode="practice")
        .order_by("position")
        .values_list("run_id", "score")
    ):
        groups.setdefault(run, []).append(value)
    pairs = [(mean(v[::2]), mean(v[1::2])) for v in groups.values() if len(v) >= 4]
    if len(pairs) < 20:
        return None
    try:
        r = correlation(*zip(*pairs))
        return round(2 * r / (1 + r), 3) if r > 0 else None
    except StatisticsError:
        return None


def skill_changes(rows):
    """Pair a learner's first and last completed estimates for the same skill."""
    from statistics import mean

    pairs = {}
    observations = (
        rows.filter(run__finished=True, assisted=False, score__isnull=False)
        .exclude(run__mode="practice")
        .order_by("created", "pk")
        .values_list("user_id", "language", "skill", "run_id", "run__result")
    )
    for user, language, skill, run_id, result in observations.iterator():
        value = result.get("scores", {}).get(skill)
        if type(value) not in (int, float):
            continue
        key = (user, language, skill)
        first, _ = pairs.get(key, ((run_id, value), None))
        pairs[key] = (first, (run_id, value))
    groups = defaultdict(list)
    for (_, language, skill), (first, last) in pairs.items():
        if first[0] != last[0]:
            groups[language, skill].append(last[1] - first[1])
    return [
        dict(
            language=lang,
            skill=skill,
            learners=len(values),
            mean_change=round(mean(values), 3),
        )
        for (lang, skill), values in sorted(groups.items())
        if len(values) >= 5
    ]


@api_view(["GET"])
def report(request, compact=False):
    a = account(request.user)
    require(request.user.has_perm("study.analytics"))
    today = timezone.localdate()
    q = request.query_params
    try:
        start = parse_date(q.get("from", str(today - timedelta(days=29))))
        end = parse_date(q.get("to", str(today)))
        lang = q.get("language", "")
        if (
            not start
            or not end
            or not 0 <= (end - start).days <= 366
            or end > today
            or (lang and lang not in PACKS)
        ):
            raise ValueError()
    except ValueError:
        raise ValidationError("Select a valid language and up to 367 days.") from None
    audit(
        a, "metrics.summary" if compact else "metrics.report", f"{start}/{end}/{lang}"
    )
    span = (start, end)
    consent = Account.objects.filter(
        settings__analytics=True, settings__consent_version=settings.CONSENT_VERSION
    )
    attempts = Attempt.objects.filter(
        user_id__in=consent.values("user"), analytics_version=settings.CONSENT_VERSION
    )
    usage = Usage.objects.filter(created__date__range=span)
    orders = Order.objects.filter(created__date__range=span)
    if lang:
        attempts = attempts.filter(language=lang)
        usage = usage.filter(language=lang)
        orders = orders.filter(revision__course__language=lang)
    now = attempts.filter(created__date__range=span)
    days = (end - start).days + 1
    old = (
        attempts.filter(
            created__date__range=(
                start - timedelta(days=days),
                start - timedelta(days=1),
            )
        )
        .values("user")
        .distinct()
    )
    users = now.values("user").distinct()

    def safe(n):
        return n if n >= 5 else None

    n = safe(users.count())
    prior = safe(old.count())
    returning = safe(users.filter(user_id__in=old).count())
    money = list(
        orders.filter(status="paid")
        .values("currency")
        .annotate(
            sales=Count("pk"),
            gross_minor=Sum("amount"),
            commission_minor=Sum("commission"),
        )
    )
    # Subscriptions cover all tracks. A language filter includes only course sales.
    invoices = SubscriptionInvoice.objects.filter(paid__date__range=span)
    cancellations = Order.objects.filter(
        revision=None,
        status="cancelled",
        event_time__gte=int(
            timezone.make_aware(datetime.combine(start, time.min)).timestamp()
        ),
        event_time__lt=int(
            timezone.make_aware(
                datetime.combine(end + timedelta(days=1), time.min)
            ).timestamp()
        ),
    )
    data = dict(
        subscriptions=[]
        if lang
        else list(
            invoices.values("currency").annotate(
                invoices=Count("pk"), gross_minor=Sum("amount")
            )
        ),
        active=n,
        previous=prior,
        returning=returning,
        retention=round(returning / prior, 3) if prior and returning else None,
        sales=money,
        worker=worker_ok(),
        jobs_failed=Job.objects.filter(state="failed").count(),
        ai=usage.aggregate(
            calls=Count("pk"),
            errors=Count("pk", filter=Q(success=False)),
            latency_ms=Avg("latency_ms"),
            usd=Sum("estimated_usd"),
            unpriced=Count("pk", filter=Q(estimated_usd=None)),
        ),
    )
    if compact:
        return Response(data)
    converted = safe(
        orders.filter(buyer__user_id__in=users, status__in=("active", "paid"))
        .values("buyer")
        .distinct()
        .count()
    )
    cohorts = []
    for group in (
        consent.filter(user__date_joined__date__range=span)
        .annotate(month=TruncMonth("user__date_joined"))
        .values("month")
        .annotate(total=Count("pk"))
        .filter(total__gte=5)
    ):
        month = group["month"]
        active = safe(
            users.filter(
                user__date_joined__year=month.year, user__date_joined__month=month.month
            ).count()
        )
        cohorts.append(
            dict(
                month=month.strftime("%Y-%m"), registered=group["total"], active=active
            )
        )
    data.update(
        cohorts=cohorts,
        conversion=round(converted / n, 3) if n and converted else None,
        churned=None if lang else safe(cancellations.count()),
        progression=skill_changes(now) if n else [],
        reliability=reliability(now) if n else None,
        completion=list(
            Enrollment.objects.filter(
                created__date__range=span,
                student__in=consent,
                analytics_version=settings.CONSENT_VERSION,
                revision__course__language__in=[lang] if lang else PACKS.keys(),
            )
            .values("revision__course__language")
            .annotate(
                learners=Count("student", distinct=True),
                started=Count("pk"),
                completed=Count("awarded"),
            )
            .filter(learners__gte=5)
        ),
        skills=list(
            now.filter(assisted=False, score__isnull=False)
            .values("language", "skill", "level")
            .annotate(
                learners=Count("user", distinct=True),
                mean=Avg("score"),
                responses=Count("pk"),
            )
            .filter(learners__gte=5)
        ),
        providers=list(
            usage.values("language", "purpose", "provider", "model").annotate(
                calls=Count("pk"),
                valid=Count("pk", filter=Q(success=True)),
                quality=Avg("quality"),
                latency_ms=Avg("latency_ms"),
                seconds=Sum("audio_seconds"),
                usd=Sum("estimated_usd"),
            )
        ),
        routes=list(
            Metric.objects.filter(day__range=span)
            .values("route")
            .annotate(requests=Sum("calls"), errors=Sum("failed"), ms=Sum("elapsed_ms"))
        ),
        pending=Course.objects.filter(status="pending").count()
        + Review.objects.filter(status="pending").count(),
        mail=list(
            Job.objects.filter(kind="mail", created__date__range=span)
            .values("state")
            .annotate(count=Count("pk"))
        ),
    )
    return Response(data)
