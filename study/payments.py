"""Hosted checkout. Only verified provider events can grant paid access."""

import hashlib
import hmac
import json
import time
import uuid
from datetime import UTC, datetime

import httpx
from django.conf import settings as cfg
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404 as get
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from rest_framework.exceptions import ValidationError

from .budget import premium
from .models import Account, Course, Enrollment, Order, Receipt, SubscriptionInvoice
from .platform import audit, enabled, enqueue, limit, require, uid

ACTIONS = {"onboard", "checkout", "portal", "refund"}


def available(a):
    return bool(
        enabled("billing", a)
        and cfg.STRIPE_KEY
        and cfg.STRIPE_WEBHOOK_SECRET
        and cfg.MERCHANT
        and cfg.OPERATOR
        and cfg.CONTACT
        and cfg.TERMS
        and cfg.SITE_URL.startswith("https://")
    )


def stripe(path, data, key):
    try:
        r = httpx.post(
            "https://api.stripe.com/v1/" + path,
            data=data,
            timeout=12,
            headers={
                "Authorization": "Bearer " + cfg.STRIPE_KEY,
                "Idempotency-Key": str(key),
            },
        )
        r.raise_for_status()
        return r.json()
    except (httpx.HTTPError, ValueError):
        raise ValidationError(
            "Payment service unavailable. Check your orders before retrying."
        ) from None


def act(a, op, d):
    require(
        available(a) and a.verified,
        "Payments are unavailable or the email is unverified.",
    )
    limit("pay", a.pk, 10)
    base = cfg.SITE_URL + "/#classes"
    audit(a, "payment." + op)
    if op == "portal":
        require(a.customer)
        return stripe(
            "billing_portal/sessions",
            {"customer": a.customer, "return_url": base},
            uuid.uuid4(),
        )["url"]
    if op == "onboard":
        require(a.user.has_perm("study.teach") and a.teacher_verified)
        if not a.seller:
            a.seller = stripe(
                "accounts",
                {"type": "express", "capabilities[transfers][requested]": "true"},
                a.pk,
            )["id"]
            a.save(update_fields=["seller"])
        return stripe(
            "account_links",
            dict(
                type="account_onboarding",
                account=a.seller,
                refresh_url=base,
                return_url=base,
            ),
            uuid.uuid4(),
        )["url"]
    if op == "refund":
        require(a.user.has_perm("study.moderate"))
        order = get(Order, pk=uid(d), status="paid", revision__isnull=False)
        require(order.buyer_id != a.pk and order.revision.course.teacher_id != a.pk)
        stripe(
            "refunds",
            dict(
                payment_intent=order.intent,
                reverse_transfer="true",
                refund_application_fee="true",
            ),
            "refund-" + str(order.pk),
        )
        audit(a, "refund.requested", order.pk)
        return ""
    require(op == "checkout")
    if not a.customer:
        a.customer = stripe(
            "customers", {"email": a.user.email}, "customer-" + str(a.pk)
        )["id"]
        a.save(update_fields=["customer"])
    params = {
        "customer": a.customer,
        "success_url": base,
        "cancel_url": base,
        "automatic_tax[enabled]": "true",
        "customer_update[address]": "auto",
        "line_items[0][quantity]": 1,
    }
    with transaction.atomic():
        Account.objects.select_for_update().get(pk=a.pk)
        recent = Order.objects.filter(
            buyer=a,
            status="pending",
            created__gt=timezone.now() - timezone.timedelta(minutes=31),
        )
        if d.get("id"):
            c = get(
                Course.objects.select_for_update(),
                status="published",
                price__gt=0,
                pk=uid(d),
                language=a.language,
            )
            require(
                c.teacher != a
                and c.teacher.payouts
                and c.teacher.teacher_verified
                and c.teacher.seller
                and c.currency in cfg.CURRENCIES
            )
            require(
                cfg.COMMISSION_BPS.isdigit()
                and 0 <= int(cfg.COMMISSION_BPS) <= 10000
                and d.get("version") == c.published.version
                and d.get("price") == c.price
                and d.get("currency") == c.currency
            )
            require(
                not recent.filter(revision__course=c).exists()
                and not Enrollment.objects.filter(
                    student=a, revision=c.published, revoked=False
                ).exists()
            )
            fee = c.price * int(cfg.COMMISSION_BPS) // 10000
            order = Order.objects.create(
                buyer=a,
                revision=c.published,
                currency=c.currency,
                amount=c.price,
                commission=fee,
            )
            params.update(
                {
                    "mode": "payment",
                    "line_items[0][price_data][currency]": c.currency,
                    "line_items[0][price_data][unit_amount]": c.price,
                    "line_items[0][price_data][tax_behavior]": "inclusive",
                    "line_items[0][price_data][product_data][name]": c.published.title,
                    "payment_intent_data[application_fee_amount]": fee,
                    "payment_intent_data[transfer_data][destination]": c.teacher.seller,
                }
            )
        else:
            require(
                cfg.PREMIUM_PRICE
                and not premium(a)
                and not recent.filter(revision=None).exists()
            )
            referral = uid(d, "referral") if d.get("referral") else None
            if referral:
                require(
                    referral != a.pk
                    and Account.objects.filter(pk=referral, verified=True).exists()
                )
            order = Order.objects.create(buyer=a, referral=referral)
            params.update(
                {
                    "mode": "subscription",
                    "line_items[0][price]": cfg.PREMIUM_PRICE,
                    "allow_promotion_codes": "true",
                    "subscription_data[metadata][order]": str(order.pk),
                }
            )
    params.update(
        {"metadata[order]": str(order.pk), "expires_at": int(time.time()) + 1830}
    )
    session = stripe("checkout/sessions", params, order.pk)
    Order.objects.filter(pk=order.pk).update(external=session["id"])
    return session["url"]


def apply_event(event):
    kind = event["type"]
    obj = event["data"]["object"]
    stamp = int(event["created"])
    orders = Order.objects.select_for_update()
    if kind == "invoice.paid":
        parent = obj.get("parent") or {}
        details = parent.get("subscription_details") or {}
        subscription = details.get("subscription") or obj.get("subscription")
        if not subscription:
            return
        # A paid invoice can arrive before subscription.created. Ask Stripe to
        # retry until the order is bound. This event never grants access.
        order = orders.get(subscription=subscription, revision=None)
        if (
            not order.buyer_id
            or order.buyer.customer != obj["customer"]
            or obj["status"] != "paid"
            or type(obj["amount_paid"]) is not int
            or obj["amount_paid"] < 0
            or not obj["id"]
            or len(obj["currency"]) != 3
        ):
            raise ValueError()
        fields = dict(
            amount=obj["amount_paid"],
            currency=obj["currency"],
            paid=datetime.fromtimestamp(obj["status_transitions"]["paid_at"], UTC),
        )
        invoice, created = SubscriptionInvoice.objects.get_or_create(
            pk=obj["id"], defaults=dict(order=order, **fields)
        )
        if invoice.order_id != order.pk or any(
            getattr(invoice, k) != v for k, v in fields.items()
        ):
            raise ValueError()
        if created:
            audit(None, "subscription.invoice", order.pk)
        return
    if kind == "account.updated":
        Account.objects.filter(seller=obj["id"]).exclude(seller="").update(
            payouts=bool(
                obj["payouts_enabled"]
                and obj.get("capabilities", {}).get("transfers") == "active"
            )
        )
        return
    if kind.startswith("checkout.session."):
        key = obj.get("metadata", {}).get("order")
        if not key:
            return
        order = orders.get(pk=uuid.UUID(key))
        if (
            not order.buyer_id
            or order.buyer.customer != obj.get("customer")
            or order.external != obj["id"]
        ):
            raise ValueError()
        if not order.revision_id and kind == "checkout.session.completed":
            if order.subscription and order.subscription != obj["subscription"]:
                raise ValueError()
            order.amount = obj.get("amount_total")
            order.currency = obj["currency"]
            order.subscription = obj["subscription"]
            order.save(update_fields=["amount", "currency", "subscription"])
            return
        if order.status != "pending":
            return
        if kind == "checkout.session.expired":
            order.status = "expired"
        elif kind in (
            "checkout.session.completed",
            "checkout.session.async_payment_succeeded",
        ):
            if order.revision_id:
                if obj.get("payment_status") != "paid":
                    return
                if (
                    obj["amount_total"] != order.amount
                    or obj["currency"] != order.currency
                    or not obj.get("payment_intent")
                ):
                    raise ValueError()
                order.intent = obj["payment_intent"]
                order.status = "paid"
                Enrollment.objects.update_or_create(
                    student=order.buyer,
                    revision=order.revision,
                    defaults=dict(revoked=False),
                )
            else:
                order.subscription = obj["subscription"]
                order.amount = obj.get("amount_total")
                order.currency = obj["currency"]
        else:
            return
    elif kind.startswith("customer.subscription."):
        key = obj.get("metadata", {}).get("order")
        if not key:
            return
        order = orders.get(pk=uuid.UUID(key), revision=None)
        if order.event_time > stamp or order.status == "cancelled":
            return
        if (
            not order.buyer_id
            or obj["customer"] != order.buyer.customer
            or (order.subscription and order.subscription != obj["id"])
        ):
            raise ValueError()
        item = obj["items"]["data"][0]
        if item["price"]["id"] != cfg.PREMIUM_PRICE:
            raise ValueError()
        order.subscription = obj["id"]
        order.status = (
            "cancelled"
            if kind.endswith("deleted")
            else "active"
            if obj["status"] in ("active", "trialing")
            else "inactive"
        )
        order.ends = datetime.fromtimestamp(
            item.get("current_period_end") or obj["current_period_end"], UTC
        )
        order.event_time = stamp
    elif kind in ("charge.refunded", "charge.dispute.created", "charge.dispute.closed"):
        if not obj.get("payment_intent"):
            return
        order = orders.filter(intent=obj["payment_intent"]).first()
        if not order:
            raise ValueError()
        if order.status == "refunded" or order.event_time > stamp:
            return
        if kind == "charge.refunded":
            if not obj["refunded"]:
                enqueue(
                    "partial-" + event["id"],
                    "alert",
                    {"reason": "Review partial refund"},
                )
                return
            order.status = "refunded"
        else:
            order.status = "paid" if obj.get("status") == "won" else "disputed"
            enqueue(
                "dispute-" + event["id"],
                "alert",
                {"reason": "Review dispute in provider dashboard"},
            )
        order.event_time = stamp
        Enrollment.objects.filter(student=order.buyer, revision=order.revision).update(
            revoked=order.status != "paid"
        )
    else:
        return
    order.save()
    audit(None, "order." + order.status, order.pk)


@csrf_exempt
@require_POST
def webhook(request):
    if not cfg.STRIPE_WEBHOOK_SECRET:
        return JsonResponse({}, status=404)
    try:
        parts = [
            s.split("=", 1)
            for s in request.headers.get("Stripe-Signature", "").split(",")
        ]
        timestamp = dict(parts)["t"]
        expected = hmac.new(
            cfg.STRIPE_WEBHOOK_SECRET.encode(),
            timestamp.encode() + b"." + request.body,
            hashlib.sha256,
        ).hexdigest()
        if abs(time.time() - int(timestamp)) > 300 or not any(
            k == "v1" and hmac.compare_digest(expected, v) for k, v in parts
        ):
            raise ValueError()
        event = json.loads(request.body)
        if event["livemode"] != cfg.STRIPE_KEY.startswith("sk_live_"):
            raise ValueError()
        with transaction.atomic():
            if Receipt.objects.get_or_create(pk=event["id"])[1]:
                apply_event(event)
    except (
        Order.DoesNotExist,
        Order.MultipleObjectsReturned,
        OverflowError,
        TypeError,
        KeyError,
        ValueError,
        AttributeError,
        IndexError,
    ):
        return JsonResponse({}, status=400)
    return JsonResponse({"received": True})
