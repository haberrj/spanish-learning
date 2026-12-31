import math
import uuid
from datetime import timedelta

from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as PasswordError
from django.db import transaction
from django.db.models import Count, Sum
from django.db.models.functions import TruncDate
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from . import accounts, ai, api, budget, tutor, watchdog
from . import learning as learn
from .content import SKILLS, curriculum
from .models import Attempt, Conversation, Mastery, Note, Profile, Run, Usage
from .packs import PACKS, account, owned, track
from .platform import enabled


@never_cache
@ensure_csrf_cookie
def home(request):
    return render(request, "index.html")


@api_view(["POST"])
@permission_classes([AllowAny])
@csrf_protect
def signin(request):
    if not isinstance(request.data, dict) or not all(
        isinstance(request.data.get(k), str) for k in ("username", "password")
    ):
        raise ValidationError("Provide username and password.")
    if (
        not request.data["username"]
        or not request.data["password"]
        or len(request.data["username"]) > 150
        or len(request.data["password"]) > 1024
    ):
        raise ValidationError("Enter valid credentials.")
    user = authenticate(
        request,
        username=request.data.get("username"),
        password=request.data.get("password"),
        otp=request.data.get("otp", ""),
    )
    if not user:
        return Response(
            {"detail": "Check your username, password and authentication code."},
            status=400,
        )
    login(request, user)
    return Response({"ok": True})


def chat_data(chat):
    return dict(
        id=chat.pk,
        mode=chat.mode,
        topic=chat.topic,
        turns=chat.turns,
        context=chat.context,
    )


def activity(user):
    return (
        Attempt.objects.filter(**owned(user))
        .order_by("-created")
        .values(
            "id",
            "skill",
            "level",
            "topic",
            "item",
            "prompt",
            "answer",
            "feedback",
            "assisted",
            "score",
            "xp",
            "created",
            "snapshot",
            "rating",
        )
    )


def notes(user):
    return (
        Note.objects.filter(**owned(user))
        .order_by("-updated")
        .values("id", "kind", "text", "confirmed", "source", "updated")
    )


@never_cache
@api_view(["GET"])
@permission_classes([AllowAny])
def state(request):
    user = request.user
    if not user.is_authenticated:
        return Response(
            {
                "name": None,
                "registration": enabled("registration"),
                "cookies": accounts.cookie_state(request),
            }
        )
    p = track(user)
    Conversation.objects.filter(
        **owned(user),
        temporary=True,
        updated__lt=timezone.now() - timedelta(days=1),
    ).delete()
    today = timezone.localdate()
    attempts = activity(user)
    series = (
        Attempt.objects.filter(**owned(user))
        .annotate(day=TruncDate("created"))
        .values("day")
        .annotate(xp=Sum("xp"))
        .order_by("day")
    )
    due = list(
        Mastery.objects.filter(**owned(user))
        .order_by("strength", "due")
        .values("topic", "skill", "count", "due", "strength", "streak")
    )
    for d in due:
        d["ready"] = d["due"] <= timezone.now()
    resume = (
        Run.objects.filter(**owned(user), finished=False, cancelled=False)
        .exclude(mode="practice")
        .order_by("-created")
        .first()
    )
    recent = Conversation.objects.filter(**owned(user), temporary=False).order_by(
        "-updated"
    )
    cfg = learn.prefs(p)
    plans = watchdog.routes()
    a = account(user)
    cookies = accounts.cookie_state(request, a)
    capabilities = {
        task: bool(
            plan.primary
            and a.settings.get("ai")
            and (task not in ("speech", "transcription") or a.settings.get("audio"))
        )
        for task, plan in plans.items()
    }
    return Response(
        dict(
            language=p.language,
            pack=PACKS[p.language],
            languages={k: v["native"] for k, v in PACKS.items()},
            cookies=cookies,
            services=api.options(a, cookies),
            recentCalls=list(
                Usage.objects.filter(**owned(user), success=True)
                .order_by("-created")
                .values("id", "purpose", "created", "quality")[:5]
            ),
            name=user.first_name or user.username,
            admin=user.is_staff,
            prefs=cfg,
            scores=p.scores,
            level=learn.overall(p.scores),
            xp=p.xp,
            samples={
                r["skill"]: r["count"]
                for r in Attempt.objects.filter(
                    **owned(user), assisted=False, score__isnull=False, skill__in=SKILLS
                )
                .values("skill")
                .annotate(count=Count("id"))
            },
            practiced=list(
                Attempt.objects.filter(**owned(user), created__date=today)
                .values_list("skill", flat=True)
                .distinct()
            ),
            today=today,
            series=list(series),
            count=attempts.count(),
            history=list(attempts[:250]),
            mastery=due,
            speech=capabilities["speech"],
            capabilities=capabilities,
            notes=list(notes(user)),
            resume=learn.public(resume) if resume else None,
            tests=list(
                Run.objects.filter(**owned(user), finished=True)
                .exclude(mode="practice")
                .order_by("-created")
                .values("mode", "created", "result")[:30]
            ),
            chats=list(recent.values("id", "mode", "topic", "updated")[:20]),
            topics=list(curriculum(p)),
            ai=capabilities["conversation"],
            transcribe=capabilities["transcription"],
            usage=Usage.objects.filter(user=user, created__date=today).count(),
            limit=budget.allowance(a),
            account=dict(
                id=str(a.id),
                options=a.settings,
                mfa=bool(a.mfa),
                verified=a.verified,
                teacher=user.has_perm("study.teach"),
                analytics=user.has_perm("study.analytics"),
                moderator=user.has_perm("study.moderate"),
                support=user.has_perm("study.support"),
                spend=budget.spent(a),
                budget=budget.ceiling(a),
                premium=budget.premium(a),
            ),
            news=list(tutor.stories().values("id", "title", "published", "url")[:20]),
            modes=tutor.MODES,
        )
    )


def preferences(p, data):
    if not isinstance(data, dict):
        raise ValidationError("Invalid preferences")
    cfg = learn.prefs(p)
    allowed = {
        "dialect": [row[0] for row in PACKS[p.language]["dialects"]],
        "corrections": ["End", "Immediate", "Off"],
        "mode": ["Manual", "Adaptive"],
        "starting": range(0, 7),
        "fixed": range(0, 7),
        "target": range(0, 7),
        "daily": range(10, 501),
    }
    for key, value in data.items():
        default = learn.DEFAULTS.get(key)
        if (
            key not in cfg
            or type(value) != type(default)
            and not (key == "speed" and type(value) == int)
        ):
            raise ValidationError("Invalid preference")
        if (
            key in allowed
            and value not in allowed[key]
            or isinstance(value, str)
            and len(value) > 400
        ):
            raise ValidationError("Invalid setting for " + key)
        if key == "speed" and not 0.5 <= value <= 1.4:
            raise ValidationError("Invalid speed")
        if key == "offsets" and any(
            k not in SKILLS or type(v) != int or v not in range(-5, 6)
            for k, v in value.items()
        ):
            raise ValidationError("Invalid skill difficulty.")
        cfg[key] = value
    p.preferences = cfg
    p.save(update_fields=["preferences"])


def note_action(user, data):
    if data.get("id"):
        note = get_object_or_404(Note, **owned(user), id=data["id"])
        if data.get("delete"):
            note.delete()
            return
    else:
        note = Note(**owned(user), kind=data.get("kind", "saved"))
    text = data.get("text", "")
    if (
        note.kind not in ("saved", "memory", "class")
        or not isinstance(text, str)
        or not 1 <= len(text.strip()) <= 600
    ):
        raise ValidationError("Enter a note of 1–600 characters.")
    note.text = text.strip()
    note.confirmed = True
    note.save()


@api_view(["GET"])
def export(request):
    user = request.user
    return Response(
        dict(
            **api.portfolio(user),
            preferences=learn.prefs(track(user)),
            notes=list(notes(user)),
            history=list(activity(user)),
            chats=[
                chat_data(c)
                for c in Conversation.objects.filter(**owned(user), temporary=False)
            ],
        ),
        headers={"Content-Disposition": 'attachment; filename="rumbo-export.json"'},
    )


@api_view(["POST"])
def action(request, op):
    user = request.user
    p = track(user)
    data = request.data
    if not isinstance(data, dict):
        raise ValidationError("Expected an object.")
    if op in ("submit", "cancel"):
        try:
            uuid.UUID(str(data.get("id", "")))
        except ValueError as exc:
            raise ValidationError("Invalid run ID.") from exc
    for key in ("id", "story"):
        if (
            op in ("chat", "note", "rate")
            and data.get(key)
            and (not str(data[key]).isdigit() or len(str(data[key])) > 18)
        ):
            raise ValidationError("Invalid identifier.")
    try:
        if op == "logout":
            Conversation.objects.filter(user=user, temporary=True).delete()
            logout(request)
        elif op == "language":
            code = data.get("language")
            if not isinstance(code, str) or code not in PACKS:
                raise ValidationError("Unsupported language.")
            a = account(user)
            a.language = code
            a.save(update_fields=["language"])
        elif op == "password":
            value = data.get("password", "")
            if not isinstance(value, str) or not isinstance(data.get("current"), str):
                raise ValidationError("Enter both passwords.")
            if not user.check_password(data.get("current", "")):
                raise ValidationError("Incorrect current password.")
            try:
                validate_password(value, user)
            except PasswordError as error:
                raise ValidationError(error.messages)
            user.set_password(value)
            user.save()
            update_session_auth_hash(request, user)
        elif op == "preferences":
            preferences(p, data)
        elif op == "note":
            note_action(user, data)
        elif op == "start":
            if data.get("mode", "practice") == "practice":
                return Response(learn.start(p, data))
            with transaction.atomic():
                p = Profile.objects.select_for_update().get(**owned(user))
                Run.objects.filter(
                    **owned(user), finished=False, cancelled=False
                ).exclude(mode="practice").update(cancelled=True)
                return Response(learn.start(p, data))
        elif op in ("submit", "cancel"):
            run = get_object_or_404(Run, **owned(user), pk=data.get("id"))
            if op == "submit":
                return Response(
                    learn.submit(
                        user,
                        run,
                        data,
                        analytics_version=accounts.analytics_version(
                            request, account(user)
                        ),
                    )
                )
            run.cancelled = True
            run.save(update_fields=["cancelled"])
        elif op == "clear-chats":
            Conversation.objects.filter(**owned(user)).delete()
        elif op == "rate":
            with transaction.atomic():
                attempt = get_object_or_404(
                    Attempt.objects.select_for_update(),
                    **owned(user),
                    id=data.get("id"),
                )
                rating = data.get("rating")
                if rating not in ("easy", "right", "hard") or attempt.rating:
                    raise ValidationError("Already rated or invalid rating")
                attempt.rating = rating
                attempt.save(update_fields=["rating"])
                if attempt.skill in SKILLS:
                    p = Profile.objects.select_for_update().get(**owned(user))
                    offsets = learn.prefs(p)["offsets"].copy()
                    skill = attempt.skill
                    base = (
                        learn.prefs(p)["fixed"]
                        if learn.prefs(p)["mode"] == "Manual"
                        else learn.clamp(math.floor(learn.estimate(p, skill)))
                    )
                    offsets[skill] = (
                        learn.clamp(
                            attempt.level + {"easy": 1, "hard": -1, "right": 0}[rating]
                        )
                        - base
                    )
                    preferences(p, {"offsets": offsets})
        elif op == "chat":
            if data.get("id"):
                chat = get_object_or_404(Conversation, **owned(user), id=data["id"])
                if data.get("delete"):
                    chat.delete()
                    return Response({"ok": True})
                if "message" in data:
                    message = data["message"]
                    if (
                        not isinstance(message, str)
                        or not 1 <= len(message.strip()) <= 3000
                    ):
                        raise ValidationError(
                            "Enter a message of up to 3,000 characters."
                        )
                    chat = tutor.respond(
                        p,
                        chat,
                        message.strip(),
                        data.get("voice") is True,
                        analytics_version=accounts.analytics_version(
                            request, account(user)
                        ),
                    )
            else:
                chat = tutor.new_chat(p, data)
            return Response(chat_data(chat))
        elif op == "speech":
            text = data.get("text")
            if not isinstance(text, str) or not 1 <= len(text) <= 2400:
                raise ValidationError("Invalid text for synthesis")
            return Response(ai.synthesize(user, text))
        elif op == "transcribe" and request.FILES.get("file"):
            return Response({"text": ai.transcribe(user, request.FILES["file"])})
        else:
            raise ValidationError("Unknown operation")
    except ai.Unavailable as exc:
        return Response({"detail": str(exc)}, status=503)
    return Response({"ok": True})
