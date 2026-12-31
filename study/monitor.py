"""Independent readiness probe. Runs without Django, the job queue or database secrets."""

import os
import smtplib
import ssl
import time
from dataclasses import dataclass
from email.message import EmailMessage

import httpx


def probe(origin):
    try:
        response = httpx.get(
            origin + "/health/ready", timeout=8, follow_redirects=False, trust_env=False
        )
        if response.status_code in (200, 503):
            data = response.json()
            if isinstance(data, dict):
                if data.get("database") is False:
                    return "database unavailable"
                if data.get("database") is True and data.get("worker") is False:
                    return "worker heartbeat missing"
                if (
                    response.status_code == 200
                    and data.get("database") is True
                    and data.get("worker") is True
                ):
                    return "ready"
    except (httpx.HTTPError, ValueError):
        pass
    return "readiness endpoint unavailable"


def notify(state):
    message = EmailMessage()
    message["From"] = os.environ["FROM_EMAIL"]
    message["To"] = os.environ["ALERT_EMAIL"]
    message["Subject"] = f"Rumbo {os.environ['RUMBO_ENV']} · {state}"
    message.set_content(
        "Check the web service, database and scheduler at "
        + os.environ["SITE_URL"].rstrip("/")
        + "/health/status"
    )
    # Always authenticate the SMTP peer before disclosing credentials or sending.
    with smtplib.SMTP(
        os.environ["EMAIL_HOST"], int(os.getenv("EMAIL_PORT") or 587), timeout=12
    ) as smtp:
        smtp.starttls(context=ssl.create_default_context())
        if os.getenv("EMAIL_HOST_USER"):
            smtp.login(os.environ["EMAIL_HOST_USER"], os.environ["EMAIL_HOST_PASSWORD"])
        smtp.send_message(message)


@dataclass
class Monitor:
    failures: int = 0
    alerted: bool = False
    last_sent: float = 0

    def observe(self, state, now):
        healthy = state == "ready"
        self.failures = 0 if healthy else self.failures + 1
        if healthy:
            if not self.alerted:
                return
        elif self.failures < 2 or (self.alerted and now - self.last_sent < 3600):
            return
        try:
            notify(state)
        except (OSError, ValueError, KeyError):
            # Retry on the next sample. SMTP exceptions can contain private details.
            print("Rumbo monitor could not deliver an alert.", flush=True)
            return
        self.last_sent = now
        self.alerted = not healthy


def main():
    origin = os.environ["SITE_URL"].rstrip("/")
    url = httpx.URL(origin)
    if (
        url.scheme != "https"
        or not url.host
        or url.userinfo
        or url.path != "/"
        or url.query
        or url.fragment
    ):
        raise SystemExit("Set SITE_URL to the application's HTTPS origin.")
    if not all(
        os.getenv(k) for k in ("EMAIL_HOST", "FROM_EMAIL", "ALERT_EMAIL", "RUMBO_ENV")
    ):
        raise SystemExit(
            "Configure the environment, sender, alert destination and SMTP server."
        )
    monitor = Monitor()
    while True:
        state = probe(origin)
        print("Rumbo monitor · " + state, flush=True)
        monitor.observe(state, time.monotonic())
        time.sleep(60)


if __name__ == "__main__":
    main()
