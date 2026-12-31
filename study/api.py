"""Version one web services. The same authorization rules apply to the unversioned paths."""

from django.conf import settings
from django.db.models import Count
from django.http import JsonResponse
from django.shortcuts import get_object_or_404 as get
from django.shortcuts import render
from rest_framework.decorators import api_view
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from . import accounts, classroom, payments, training, watchdog
from .models import (
    Announcement,
    Assignment,
    Attempt,
    Card,
    Case,
    Conversation,
    Course,
    Enrollment,
    Mastery,
    Membership,
    Note,
    Order,
    Profile,
    Review,
    Revision,
    Run,
    SubscriptionInvoice,
    Usage,
)
from .packs import account
from .phrases import SPANISH
from .platform import audit, limit, mail, number, require, string, uid


def options(a, cookies):
    return dict(
        billing=payments.available(a),
        subscribe=bool(settings.PREMIUM_PRICE),
        currencies=settings.CURRENCIES,
        pronunciation=settings.AUDIO_LOCALES if settings.AUDIO_KEY else [],
        portal=bool(a.customer),
        merchant=settings.MERCHANT,
        sponsor=settings.SPONSOR if (cookies["choice"] or {}).get("ads") else "",
    )


@api_view(["GET"])
def area(request, section):
    a = account(request.user)
    if section == "training":
        return Response(
            dict(
                cards=list(
                    training.cards(a).values(
                        "id", "front", "back", "deck", "due", "interval", "version"
                    )
                ),
                verbs=training.VERBS if a.language == "es" else {},
                phrases=SPANISH if a.language == "es" else {},
            )
        )
    if section == "classes":
        return Response(
            {
                **classroom.classroom_data(a),
                **options(a, accounts.cookie_state(request, a)),
                "orders": list(
                    Order.objects.filter(buyer=a)
                    .order_by("-created")
                    .values(
                        "id", "status", "amount", "currency", "ends", "revision__title"
                    )[:100]
                ),
            }
        )
    if section == "help":
        cases = Case.objects.filter(author=a)
        if a.user.has_perm("study.support"):
            cases = cases | Case.objects.filter(kind="support")
        if a.user.has_perm("study.moderate"):
            cases = cases | Case.objects.exclude(kind="support")
        public = Case.objects.filter(kind="idea", closed=True).annotate(
            count=Count("voters")
        )
        return Response(
            dict(
                announcements=list(
                    Announcement.objects.filter(published=True)
                    .order_by("-created")
                    .values("title", "message", "created")[:20]
                ),
                cases=list(
                    cases.order_by("-created").values(
                        "id", "text", "kind", "target", "reply", "closed"
                    )[:100]
                ),
                ideas=list(public.values("id", "reply", "count")),
            )
        )
    if section == "moderation":
        require(request.user.has_perm("study.moderate"))
        audit(a, "moderation.queue")
        return Response(
            dict(
                listings=[
                    dict(
                        id=c.pk,
                        kind="course",
                        lesson=classroom.public_revision(c.published, True),
                        price=c.price,
                        currency=c.currency,
                    )
                    for c in Course.objects.filter(status="pending")
                ],
                reviews=list(
                    Review.objects.filter(status="pending").values(
                        "id", "stars", "text"
                    )
                ),
                orders=list(
                    Order.objects.filter(status="paid").values(
                        "id", "revision__title", "amount", "currency"
                    )[:100]
                ),
            )
        )
    raise ValidationError("Unknown area.")


SECURITY = {
    "budget",
    "setup-mfa",
    "confirm-mfa",
    "disable-mfa",
    "erase",
    "privacy",
    "revoke-sessions",
}
TRAINING = {"import", "sync", "remove-card"}
SUPPORT = {"idea", "support", "vote", "resolve", "quality"}


@api_view(["POST"])
def action(request, op):
    user = request.user
    a = account(user)
    d = request.data
    if not isinstance(d, dict):
        raise ValidationError("Expected an object.")
    if op in SECURITY:
        result = accounts.security(request, a, op, d)
    elif op in TRAINING:
        result = training.act(a, op, d)
    elif op in payments.ACTIONS:
        result = {"url": payments.act(a, op, d)}
    elif op == "draft":
        try:
            result = classroom.draft(a, d)
        except watchdog.Unavailable as exc:
            raise ValidationError(str(exc)) from None
    elif op in classroom.ACTIONS:
        if op in ("invite", "review", "report", "appeal", "publish", "complete"):
            limit(op, a.pk, 30)
        result = classroom.act(
            a, op, d, analytics_version=accounts.analytics_version(request, a)
        )
    elif op in ("support", "idea"):
        limit("support", a.pk, 10)
        result = {
            "id": Case.objects.create(
                author=a, kind=op, text=string(d, "text", 2000)
            ).pk
        }
    elif op == "resolve":
        case = get(Case, pk=uid(d))
        require(
            user.has_perm(
                "study.support" if case.kind == "support" else "study.moderate"
            )
        )
        case.closed = True
        case.reply = string(d, "reply", 1000)
        case.save()
        audit(a, "resolve", case.pk)
        if case.author.verified:
            mail(case.author, "Support update", "Sign in to Rumbo to read your reply.")
        result = {}
    elif op == "vote":
        case = get(Case, pk=uid(d), kind="idea", closed=True)
        if d.get("remove"):
            case.voters.remove(a)
        else:
            case.voters.add(a)
        result = {}
    elif op == "quality":
        row = get(
            Usage,
            user=user,
            language=a.language,
            success=True,
            pk=number(d, "id", 1, 2**63 - 1),
        )
        row.quality = number(d, "value", 1, 5)
        row.save(update_fields=["quality"])
        result = {}
    else:
        raise ValidationError("Unknown operation.")
    return Response(result)


def certificate(request, pk):
    if request.method != "GET":
        return JsonResponse({}, status=405)
    obj = (
        Enrollment.objects.filter(pk=pk, awarded__isnull=False, revoked=False)
        .exclude(revision__course__status="blocked")
        .first()
    )
    if not obj:
        obj = get(Assignment, pk=pk, member__status="active", awarded__isnull=False)
        require_active = obj.revision.course.status != "blocked"
        if not require_active:
            return JsonResponse({}, status=404)
    data = dict(
        id=pk,
        title=obj.revision.title,
        version=obj.revision.version,
        completed=obj.awarded.date(),
        criteria=f"All {len(obj.revision.units)} exercises answered correctly.",
        notice="Rumbo course completion only. No accreditation or official CEFR qualification.",
    )
    if "text/html" in request.headers.get("Accept", ""):
        return render(request, "certificate.html", data)
    return JsonResponse(data)


def portfolio(user):
    a = account(user)

    def rows(qs, omit=()):
        fields = [
            f.attname
            for f in qs.model._meta.fields
            if f.attname
            not in (
                *omit,
                "user_id",
                "account_id",
                "student_id",
                "author_id",
                "buyer_id",
            )
        ]
        return list(qs.values(*fields))

    audit(a, "export")
    return dict(
        account=dict(
            id=a.pk,
            username=user.username,
            email=user.email,
            settings=a.settings,
            biography=a.biography,
            language=a.language,
        ),
        tracks=rows(Profile.objects.filter(user=user)),
        all_history=rows(Attempt.objects.filter(user=user)),
        all_notes=rows(Note.objects.filter(user=user)),
        conversations=rows(Conversation.objects.filter(user=user, temporary=False)),
        progress=rows(Mastery.objects.filter(user=user)),
        assessments=rows(Run.objects.filter(user=user), ["current"]),
        cards=rows(Card.objects.filter(account=a)),
        usage=rows(Usage.objects.filter(user=user)),
        classes=rows(Membership.objects.filter(student=a)),
        assignments=rows(Assignment.objects.filter(member__student=a)),
        enrollments=rows(Enrollment.objects.filter(student=a)),
        reviews=rows(Review.objects.filter(enrollment__student=a)),
        authored=rows(Revision.objects.filter(course__teacher=a)),
        cases=rows(Case.objects.filter(author=a)),
        orders=rows(Order.objects.filter(buyer=a), ["referral"]),
        invoices=rows(SubscriptionInvoice.objects.filter(order__buyer=a)),
    )
