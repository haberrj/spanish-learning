"""Generate local credentials without overwriting an existing configuration."""

from pathlib import Path
import secrets
import os

template = Path(".env.example").read_text()
for key in ["SECRET_KEY", "DB_PASSWORD"]:
    template = template.replace(key + "=\n", key + "=" + secrets.token_hex(40) + "\n")
try:
    with open(".env", "x", opener=lambda name, flags: os.open(name, flags, 0o600)) as f:
        f.write(template)
except FileExistsError:
    print("Keeping existing .env")
