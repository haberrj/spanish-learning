"""Rumbo's task policy and execution boundary. No prompts, keys, or payloads in Usage."""

import time
import uuid
from dataclasses import dataclass
from decimal import Decimal

import httpx
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .budget import allowance, ceiling, estimate, spent
from .models import Account, AIModel, Protocol, Task, TaskRoute, Usage
from .packs import account, language
from .platform import enqueue, trace_usage
from .providers import ProviderRefusal, parse_output, providers, request_for


class Unavailable(Exception):
    """Safe to display. Never wrap a provider's raw error message in this type."""


class InvalidOutput(ValueError):
    """Output failed a task check before it could be used for learning."""


class Disagreement(Unavailable):
    """A second assessment did not approve the proposed score."""


@dataclass(frozen=True)
class Plan:
    task: str
    primary: AIModel | None
    fallback: AIModel | None = None
    reviewer: AIModel | None = None
    inherited: bool = False


def resolve(route):
    task = route.task
    if route.mode == TaskRoute.Mode.OFF:
        return Plan(task, None)
    if route.mode == TaskRoute.Mode.CUSTOM:
        return Plan(task, route.primary, route.fallback, route.reviewer)
    protocol, model = {
        Task.TRANSCRIPTION: (Protocol.TRANSCRIPTION, settings.TRANSCRIBE_MODEL),
        Task.SPEECH: (Protocol.SPEECH, settings.SPEECH_MODEL),
    }.get(task, (Protocol.CHAT, settings.AI_MODEL))
    target = (
        AIModel(provider="default", model=model, protocol=protocol) if model else None
    )
    return Plan(task, target, inherited=True)


def routes():
    rows = TaskRoute.objects.select_related("primary", "fallback", "reviewer")
    return {row.task: resolve(row) for row in rows}


def route(task):
    return resolve(
        TaskRoute.objects.select_related("primary", "fallback", "reviewer").get(pk=task)
    )


def enabled(task):
    return route(task).primary is not None


def reserve(user, task, target, role, request_id, *, needs_review, payload):
    # Serialize the quota decision only, never slow network I/O.
    with transaction.atomic():
        a = Account.objects.select_for_update().get(pk=account(user).pk)
        if not a.settings.get("ai") or (
            task in ("transcription", "speech", "pronunciation")
            and not a.settings.get("audio")
        ):
            raise Unavailable("Enable the required AI and audio consent in Settings.")
        cost = estimate(target, payload)
        cap_usd = ceiling(a)
        if cap_usd is not None:
            if cost is None:
                raise Unavailable("This route needs rates to run with a budget.")
            total = spent(a) + cost
            if total > cap_usd:
                raise Unavailable("Daily AI budget reached.")
            if total >= cap_usd * Decimal("0.8"):
                enqueue(
                    f"budget-{a.pk}-{timezone.localdate()}",
                    "alert",
                    {"reason": "AI budget at 80%"},
                )
        cap = allowance(a)
        used = Usage.objects.filter(
            user=user, created__date=timezone.localdate()
        ).count()
        if used >= cap:
            raise Unavailable("Today's AI allowance has been used.")
        if needs_review and used + 2 > cap:
            raise Unavailable(
                "This assessment requires two remaining AI requests for grading and review."
            )
        return Usage.objects.create(
            user=user,
            language=language(user),
            model=target.model,
            provider=target.provider,
            purpose=task,
            role=role,
            request_id=request_id,
            reserved_usd=cost or 0,
            estimated_usd=cost if "seconds" in payload or "text" in payload else None,
            characters=len(payload.get("text", "")),
            audio_seconds=payload.get("seconds"),
            failure="pending",
        )


def meter(row, target, data):
    if not isinstance(data, dict):
        return

    def count(value):
        return value if type(value) == int and 0 <= value < 10**8 else None

    row.input_tokens = count(data.get("input_tokens", data.get("prompt_tokens")))
    row.output_tokens = count(data.get("output_tokens", data.get("completion_tokens")))
    row.tokens = count(data.get("total_tokens")) or (row.input_tokens or 0) + (
        row.output_tokens or 0
    )
    if None not in (
        row.input_tokens,
        row.output_tokens,
        target.input_rate,
        target.output_rate,
    ):
        row.estimated_usd = (
            row.input_tokens * target.input_rate
            + row.output_tokens * target.output_rate
        ) / Decimal(1_000_000)


def dispatch(user, plan, payload, check, *, request_id=None, review=False):
    """One explicit backup at most. Do not retry quota, policy, auth or reviewer rejections."""
    available = providers()
    needs_review = plan.reviewer is not None and not review
    if needs_review and plan.reviewer.provider not in available:
        raise Unavailable("Ask the administrator to check the assessment reviewer.")
    targets = (
        [("review", plan.reviewer)]
        if review
        else [("primary", plan.primary), ("fallback", plan.fallback)]
    )
    request_id = request_id or uuid.uuid4()
    for role, target in targets:
        if target is None:
            break
        provider = available.get(target.provider)
        if (
            not provider
            or target.protocol not in TaskRoute(task=plan.task).compatible()
        ):
            raise Unavailable(
                "AI route misconfigured. Ask the administrator to check the selected provider."
            )
        path, kwargs = request_for(target, payload)
        headers = {"Authorization": "Bearer " + provider.key} if provider.key else {}
        row = reserve(
            user,
            plan.task,
            target,
            role,
            request_id,
            needs_review=needs_review,
            payload=payload,
        )
        started = time.monotonic()
        try:
            response = httpx.post(
                provider.url + path, headers=headers, timeout=35, **kwargs
            )
            response.raise_for_status()
            if target.protocol == Protocol.SPEECH:
                value = response.content
                # Accept an ID3 tag or an MPEG frame sync. Reject HTML/error pages.
                if not 4 <= len(value) <= 8 * 1024 * 1024 or not (
                    value.startswith(b"ID3")
                    or (value[0] == 255 and value[1] & 224 == 224)
                ):
                    raise InvalidOutput()
            else:
                body = response.json()
                if not isinstance(body, dict):
                    raise InvalidOutput()
                meter(row, target, body.get("usage"))
                value = parse_output(target, body)
            result = check(value)
            row.success = True
            row.failure = ""
            return result
        except ProviderRefusal:
            row.failure = "refused"
            raise Unavailable(
                "The provider declined this request. Try a different response."
            ) from None
        except Disagreement:
            row.failure = "review_disagreement"
            raise
        except httpx.HTTPStatusError as exc:
            code = exc.response.status_code
            row.failure = f"http_{code}"
            if code not in (408, 429) and not 500 <= code <= 599:
                raise Unavailable(
                    "Provider rejected the request. Check the AI usage report."
                ) from None
        except httpx.InvalidURL:
            row.failure = "invalid_url"
            raise Unavailable(
                "Ask the administrator to check the AI provider URL."
            ) from None
        except httpx.TimeoutException:
            row.failure = "timeout"
        except httpx.HTTPError:
            row.failure = "connection"
        except (ValueError, TypeError, KeyError, AttributeError, IndexError):
            row.failure = "invalid_response"
        finally:
            row.latency_ms = min(
                2_000_000_000, int((time.monotonic() - started) * 1000)
            )
            row.save()
            trace_usage(row)
    if not plan.primary:
        raise Unavailable("This task has no enabled AI model.")
    raise Unavailable("No valid AI response. Please retry or use guided practice.")
