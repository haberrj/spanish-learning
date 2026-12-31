"""Read application credentials from one environment-specific secret projection."""

import json
import os
from pathlib import Path

CREDENTIALS = frozenset(
    {
        "DATABASE_URL",
        "SECRET_KEY",
        "OLD_SECRET_KEYS",
        "DATA_KEYS",
        "AI_KEY",
        "AI_EXTRA_PROVIDERS",
        "OPENAI_API_KEY",
        "MISTRAL_API_KEY",
        "AUDIO_KEY",
        "STRIPE_KEY",
        "STRIPE_WEBHOOK_SECRET",
        "EMAIL_HOST_PASSWORD",
    }
)


def source(environment):
    filename = os.getenv("RUMBO_SECRETS_FILE")
    if not filename:
        return os.getenv
    try:
        bundle = json.loads(Path(filename).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ValueError("Cannot load the Rumbo secret file.") from None
    if not isinstance(bundle, dict) or bundle.pop("RUMBO_ENV", None) != environment:
        raise ValueError("Secret file belongs to a different environment.")
    if bundle.keys() - CREDENTIALS or any(
        not isinstance(v, str) for v in bundle.values()
    ):
        raise ValueError("Invalid credential names or types in the secret file.")
    if not all(bundle.get(k) for k in ("DATABASE_URL", "SECRET_KEY", "DATA_KEYS")):
        raise ValueError(
            "Secret file needs database, signing and field encryption keys."
        )
    if any(os.getenv(k) for k in CREDENTIALS):
        raise ValueError(
            "Remove inline application credentials when using a secret file."
        )
    return bundle.get


def flags(raw):
    values = json.loads(raw or "{}")
    if not isinstance(values, dict):
        raise ValueError("FEATURES must be a JSON object.")
    for name, value in values.items():
        if isinstance(value, bool):
            continue
        if name in ("billing", "ads") and type(value) is int and 0 <= value <= 100:
            continue
        raise ValueError(
            "Use boolean flags or a rollout from 0 to 100 for billing and ads."
        )
    return values
