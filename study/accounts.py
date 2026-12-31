import time
import uuid

import pyotp
from django.conf import settings
from django.contrib.auth import logout, update_session_auth_hash
from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core import signing
from django.core.exceptions import ValidationError as Bad
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.utils.crypto import constant_time_compare, salted_hmac
from django.views.decorators.csrf import csrf_protect
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .models import (
    Account,
    Attempt,
    Course,
    Enrollment,
    Generated,
    Job,
    Order,
    Slot,
)
from .packs import account
from .platform import audit, enabled, limit, mail, require, string


def code_valid(actor, code):
    if not actor.mfa:
        return True
    step = int(time.time() // 30)
    return (
        isinstance(code, str)
        and code.isascii()
        and pyotp.TOTP(actor.mfa).verify(code)
        and bool(
            Account.objects.filter(pk=actor.pk, last_step__lt=step).update(
                last_step=step
            )
        )
    )


class Authentication(ModelBackend):
    """The admin login uses the same backend. MFA users sign in through the studio first."""

    def authenticate(self, request, username=None, password=None, otp="", **kwargs):
        user = super().authenticate(
            request, username=username, password=password, **kwargs
        )
        if user and code_valid(account(user), otp):
            return user


def binding(user):
    return salted_hmac(
        "rumbo/account", f"{user.password}|{user.email}|{user.is_active}"
    ).hexdigest()


def password(value, user):
    if not isinstance(value, str) or not 10 <= len(value) <= 256:
        raise ValidationError("Use 10–256 characters.")
    try:
        validate_password(value, user)
    except Bad as exc:
        raise ValidationError(exc.messages)
    return value


def send_link(actor, op):
    token = signing.dumps([str(actor.pk), binding(actor.user)], salt=op)
    purpose = "Verify your email" if op == "verify" else "Reset your password"
    url = settings.SITE_URL + "/#" + op + "=" + token
    mail(
        actor,
        purpose + " · Rumbo",
        f"{purpose} using this link within 30 minutes.\n\n{url}\n\nIgnore this email if you did not request it.",
    )


@api_view(["POST"])
@permission_classes([AllowAny])
@csrf_protect
def public_account(request, op):
    data = request.data
    if not isinstance(data, dict):
        raise ValidationError("Expected an object.")
    limit("account", request.META.get("REMOTE_ADDR"), 12)
    if op in ("register", "forgot"):
        email = string(data, "email", 254).lower()
        try:
            validate_email(email)
        except Bad:
            raise ValidationError("Enter a valid email address.") from None
        limit("mail", email, 4, 3600)
        if op == "register":
            require(enabled("registration"))
            name = string(data, "username", 100)
            if not name.replace("_", "").replace("-", "").isalnum() or data.get(
                "company"
            ):
                raise ValidationError("Choose a username with letters, digits, _ or -.")
            user = User(username=name, email=email, is_active=False)
            user.set_password(password(data.get("password"), user))
            try:
                with transaction.atomic():
                    if not User.objects.filter(email__iexact=email).exists():
                        user.save()
                        send_link(
                            Account.objects.create(
                                user=user, settings={"registration": True}
                            ),
                            "verify",
                        )
                    else:
                        pending = Account.objects.filter(
                            user__email__iexact=email,
                            user__is_active=False,
                            verified=False,
                            settings__registration=True,
                        ).first()
                        if pending:
                            send_link(pending, "verify")
            except IntegrityError:
                pass
        else:
            for user in User.objects.filter(email__iexact=email, is_active=True)[:3]:
                if user.has_usable_password():
                    send_link(account(user), "reset")
        return Response({"detail": "Check your email if the account is eligible."})
    if op not in ("verify", "reset"):
        raise ValidationError("Unknown action.")
    try:
        pk, digest = signing.loads(string(data, "token", 1000), salt=op, max_age=1800)
    except signing.BadSignature:
        raise ValidationError("Invalid or expired link.") from None
    with transaction.atomic():
        a = (
            Account.objects.select_for_update()
            .select_related("user")
            .filter(pk=pk)
            .first()
        )
        if not a or not constant_time_compare(digest, binding(a.user)):
            raise ValidationError("Invalid or expired link.")
        if op == "verify":
            require(not a.verified and a.settings.get("registration"))
            a.verified = True
            a.save(update_fields=["verified"])
            a.user.is_active = True
            # The owner of the mailbox must prove knowledge of the signup password too.
            require(
                isinstance(data.get("password"), str)
                and a.user.check_password(data["password"]),
                "Enter the password used to register.",
            )
        else:
            require(a.user.is_active and code_valid(a, data.get("otp", "")))
            a.user.set_password(password(data.get("password"), a.user))
        a.user.save()
        audit(a, op)
    return Response({"detail": "Account updated. You can sign in."})


COOKIE_NAME = "rumbo_choices"
COOKIE_AGE = 180 * 86400


@transaction.atomic
def save_privacy(actor, changes, *, consent_version=None):
    switches = ("ai", "audio", "ads", "analytics", "reminders", "weekly", "streaks")
    if not changes or any(
        k not in switches or type(v) != bool for k, v in changes.items()
    ):
        raise ValidationError("Check consent options.")
    a = Account.objects.select_for_update().get(pk=actor.pk)
    if changes.get("reminders") or changes.get("weekly"):
        require(
            a.verified and a.user.email, "Verify your email before enabling reminders."
        )
    a.settings.update(changes)
    if consent_version is not None:
        a.settings["consent_version"] = consent_version
    a.save(update_fields=["settings"])
    actor.settings = a.settings
    for key, value in changes.items():
        audit(a, "allow" if value else "withdraw", key)
    if changes.get("ai") is False:
        Generated.objects.filter(account=a).delete()
    if changes.get("analytics") is False:
        # Keep the learner's own history. Never re-enrol old activity on opt-in.
        Attempt.objects.filter(user_id=a.user_id).exclude(analytics_version=0).update(
            analytics_version=0
        )
        Enrollment.objects.filter(student=a).exclude(analytics_version=0).update(
            analytics_version=0
        )


def cookie_state(request, actor=None):
    version = settings.CONSENT_VERSION
    ads_enabled = bool(settings.SPONSOR and enabled("ads", actor))
    value = request.get_signed_cookie(COOKIE_NAME, default="", max_age=COOKIE_AGE)
    result = dict(version=version, advertising=ads_enabled, choice=None)
    parts = value.split(".")
    if (
        len(parts) != 4
        or parts[:2] != [str(version), str(int(ads_enabled))]
        or parts[2] not in ("0", "1")
        or parts[3] not in (("0", "1") if ads_enabled else ("0",))
    ):
        return result
    choice = dict(analytics=parts[2] == "1", ads=parts[3] == "1")
    if actor:
        # A browser opt-in alone never enables another person's account.
        saved = actor.settings
        if any(saved.get(k, False) != v for k, v in choice.items()):
            return result
        if any(choice.values()) and saved.get("consent_version") != version:
            return result
    result["choice"] = choice
    return result


def analytics_version(request, actor):
    state = cookie_state(request, actor)
    return state["version"] if (state["choice"] or {}).get("analytics") else 0


@api_view(["POST"])
@permission_classes([AllowAny])
@csrf_protect
def cookies(request):
    actor = account(request.user) if request.user.is_authenticated else None
    state = cookie_state(request, actor)
    d = request.data
    if (
        not isinstance(d, dict)
        or set(d) != {"version", "analytics", "ads"}
        or type(d["version"]) is not int
        or d["version"] != state["version"]
        or type(d["analytics"]) is not bool
        or type(d["ads"]) is not bool
        or (d["ads"] and not state["advertising"])
    ):
        raise ValidationError("Cookie options have changed. Reload to review them.")
    limit("cookie-choice", actor.pk if actor else request.META.get("REMOTE_ADDR"), 60)
    choice = dict(analytics=d["analytics"], ads=d["ads"])
    if actor:
        save_privacy(actor, choice, consent_version=state["version"])
    response = Response(dict(**state, saved=True))
    response.data["choice"] = choice
    value = ".".join(
        str(int(v))
        for v in (state["version"], state["advertising"], d["analytics"], d["ads"])
    )
    response.set_signed_cookie(
        COOKIE_NAME,
        value,
        max_age=COOKIE_AGE,
        httponly=True,
        secure=settings.SESSION_COOKIE_SECURE,
        samesite="Lax",
    )
    return response


def security(request, a, op, d):
    user = request.user
    if op == "budget":
        from decimal import Decimal, InvalidOperation

        from django.core.validators import DecimalValidator

        value = string(d, "value", 12, True)
        try:
            budget = Decimal(value) if value else None
            if budget is not None:
                DecimalValidator(9, 4)(budget)
                if budget < 0:
                    raise ValueError()
        except (Bad, ValueError, InvalidOperation):
            raise ValidationError(
                "Enter a nonnegative amount up to 99999.9999."
            ) from None
        a.settings["budget"] = str(budget) if budget is not None else ""
        a.save(update_fields=["settings"])
        audit(a, "budget")
        return {}
    if op == "privacy":
        if d.get("ads") or d.get("analytics"):
            raise ValidationError("Review the current options in Cookie settings.")
        save_privacy(a, d)
        return {}
    if op == "confirm-mfa":
        limit("activate", a.pk, 10)
        key = request.session.pop("new_mfa", None)
        code = string(d, "otp", 6)
        require(
            key and not a.mfa and code.isascii() and pyotp.TOTP(key).verify(code),
            "Check your code.",
        )
        a.mfa = key
        a.last_step = int(time.time() // 30)
        a.save(update_fields=["mfa", "last_step"])
        revoke_others(request)
        audit(a, op)
        return {}
    limit("sensitive", a.pk, 10)
    require(
        isinstance(d.get("current"), str)
        and user.check_password(d["current"])
        and code_valid(a, d.get("otp", "")),
        "Check your password and authentication code.",
    )
    if op == "setup-mfa":
        require(not a.mfa)
        key = pyotp.random_base32()
        request.session["new_mfa"] = key
        return {"secret": key}
    if op == "disable-mfa":
        a.mfa = ""
        a.save(update_fields=["mfa"])
        revoke_others(request)
    elif op == "revoke-sessions":
        revoke_others(request)
    elif op == "erase":
        require(d.get("confirm") == "DELETE", "Type DELETE to confirm.")
        require(
            not Order.objects.filter(
                buyer=a, subscription__gt="", status="active"
            ).exists(),
            "Cancel the subscription before erasure.",
        )
        require(
            not Course.objects.filter(teacher=a, versions__order__isnull=False).exists()
            and not a.seller,
            "Contact support to settle seller records before deletion.",
        )
        with transaction.atomic():
            audit(a, "erase")
            for j in Job.objects.filter(kind="mail").exclude(state="done"):
                if j.payload.get("account") == str(a.pk):
                    j.delete()
            for slot in Slot.objects.filter(member__student=a):
                slot.member = None
                slot.room_key = uuid.uuid4()
                slot.save()
            user.delete()
            logout(request)
        return {}
    else:
        raise ValidationError("Unknown security operation.")
    audit(a, op)
    return {}


def revoke_others(request):
    # Keep the current browser and invalidate the other stored sessions.
    from django.contrib.sessions.models import Session
    from django.utils import timezone

    for row in (
        Session.objects.filter(expire_date__gt=timezone.now())
        .exclude(pk=request.session.session_key)
        .iterator()
    ):
        if row.get_decoded().get("_auth_user_id") == str(request.user.pk):
            row.delete()
    update_session_auth_hash(request, request.user)
