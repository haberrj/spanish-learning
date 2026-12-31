"""Allowlist managed by the operator. Admin users cannot point a key at another URL."""

import json
import re
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


@dataclass(frozen=True)
class Provider:
    url: str
    key: str = field(repr=False)


def providers():
    entries = {"default": Provider(settings.AI_URL, settings.AI_KEY)}
    if settings.OPENAI_API_KEY:
        entries["openai"] = Provider(
            "https://api.openai.com/v1", settings.OPENAI_API_KEY
        )
    if settings.MISTRAL_API_KEY:
        entries["mistral"] = Provider(
            "https://api.mistral.ai/v1", settings.MISTRAL_API_KEY
        )
    if settings.OLLAMA_URL:
        entries["ollama"] = Provider(settings.OLLAMA_URL, "")
    try:
        extra = json.loads(settings.AI_EXTRA_PROVIDERS or "{}")
        if not isinstance(extra, dict):
            raise ValueError()
        for name, spec in extra.items():
            if not re.fullmatch(r"[a-z][a-z0-9_-]{0,39}", name) or name in (
                "default",
                "openai",
                "mistral",
                "ollama",
            ):
                raise ValueError()
            url = spec["url"].rstrip("/")
            key = spec.get("key", "")
            parts = urlsplit(url)
            if (
                not isinstance(key, str)
                or not parts.hostname
                or parts.username is not None
                or parts.query
                or parts.fragment
                or parts.scheme not in ("https", "http")
                or (key and parts.scheme != "https")
            ):
                raise ValueError()
            entries[name] = Provider(url, key)
    except (TypeError, KeyError, AttributeError, ValueError):
        raise ImproperlyConfigured(
            "Check AI_EXTRA_PROVIDERS. Expected named URL and key objects."
        ) from None
    return entries


def request_for(target, payload):
    """Build fresh arguments on every attempt, including when switching protocols."""
    model = target.model
    if target.protocol == "speech":
        return "/audio/speech", {
            "json": {
                "model": model,
                "voice": target.voice or settings.SPEECH_VOICE,
                "input": payload["text"],
                "response_format": "mp3",
            }
        }
    if target.protocol == "transcription":
        return "/audio/transcriptions", {
            "data": {"model": model, "language": payload.get("language", "es")},
            "files": {"file": payload["file"]},
        }
    if target.protocol == "responses":
        return "/responses", {
            "json": {
                "model": model,
                "instructions": payload["system"],
                "input": payload["message"],
                "text": {"format": {"type": "json_object"}},
                "store": False,
                "max_output_tokens": 2000,
            }
        }
    return "/chat/completions", {
        "json": {
            "model": model,
            "messages": [
                {"role": "system", "content": payload["system"]},
                {"role": "user", "content": payload["message"]},
            ],
            "response_format": {"type": "json_object"},
            "temperature": payload["temperature"],
            "max_tokens": 800,
        }
    }


class ProviderRefusal(Exception):
    """The provider declined this request. Do not send it to a backup."""


def parse_output(target, body):
    if target.protocol == "responses":
        if (body.get("incomplete_details") or {}).get("reason") == "content_filter":
            raise ProviderRefusal()
        if body.get("status") != "completed":
            raise ValueError()
        chunks = [
            chunk
            for item in body["output"]
            if item.get("type") == "message"
            for chunk in item["content"]
        ]
        if any(chunk.get("type") == "refusal" for chunk in chunks):
            raise ProviderRefusal()
        text = "".join(
            chunk["text"] for chunk in chunks if chunk.get("type") == "output_text"
        )
    elif target.protocol == "chat":
        choice = body["choices"][0]
        if choice.get("finish_reason") == "content_filter" or choice["message"].get(
            "refusal"
        ):
            raise ProviderRefusal()
        text = choice["message"]["content"]
    else:
        return body
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError()
    return data
