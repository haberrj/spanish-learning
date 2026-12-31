import base64

"""Generate local credentials without overwriting an existing configuration."""

import os
import secrets
from pathlib import Path

template = Path(".env.example").read_text()

template = template.replace(
    "DATA_KEYS=\n",
    "DATA_KEYS=" + base64.urlsafe_b64encode(secrets.token_bytes(32)).decode() + "\n",
)
for key in ["SECRET_KEY", "DB_PASSWORD"]:
    template = template.replace(
        key + "=\n", key + "=" + secrets.token_hex(40) + "\n", 1
    )
try:
    with open(".env", "x", opener=lambda name, flags: os.open(name, flags, 0o600)) as f:
        f.write(template)
except FileExistsError:
    print("Keeping existing .env")
