"""Browser smoke test. Run after building the frontend and installing Playwright."""

import os
import secrets
import tempfile
from pathlib import Path
from threading import Thread
from wsgiref.simple_server import make_server

from playwright.sync_api import sync_playwright, expect


def check(playwright, password, base):
    browser = playwright.chromium.launch(
        executable_path=os.getenv("CHROMIUM_BIN") or None
    )
    p = browser.new_page(viewport={"width": 1366, "height": 920})
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.set_default_timeout(6000)
    # Provide repeatable microphone input in CI. No external speech requests.
    p.add_init_script("""window.SpeechRecognition=class {
      start(){this.onresult({results:[[{transcript:"reservamos"}]]}); this.onend()}
      abort(){}
    };""")
    p.goto(base)

    def click(name):
        p.get_by_role("button", name=name, exact=True).first.click()
        p.locator(".working").wait_for(state="hidden")

    p.get_by_label("Username").fill("learner")
    p.get_by_label("Password").fill(password)
    click("Sign in")
    expect(p.get_by_role("heading", name="¡Hola, learner!")).to_be_visible()
    click("Practice")
    p.locator(".skill.reading").click()
    p.locator(".option").first.click()
    click("Check answer")
    click("Too easy")
    click("Save to library")
    click("My library")
    expect(p.get_by_role("button", name="Edit")).to_be_visible()
    click("Practice")
    click("Write an entry")
    p.get_by_label("Your response").fill("Ayer reservamos una mesa.")
    click("Check answer")
    click("Level tests")
    click("Start quick check")
    p.locator(".option").first.click()
    click("Submit and continue")
    click("Pause test")
    p.reload()
    click("Resume test")
    expect(p.get_by_role("button", name="Play audio")).to_be_visible()
    p.locator(".option").last.click()
    click("Submit and continue")
    p.get_by_label("Your response").fill("reservamos")
    click("Submit and continue")
    click("Speak")
    click("Submit and continue")
    click("Review answers")
    expect(p.get_by_text("CEFR estimate", exact=True)).to_be_visible()
    click("Conversation")
    click("Start conversation")
    p.get_by_label("Message").fill("Más despacio")
    click("Send")
    expect(p.get_by_text("Claro, voy a hablar más despacio.")).to_be_visible()
    click("Wrap up")
    click("Finish")
    click("Settings")
    p.get_by_label("Tutor personality").fill("Curious")
    click("Save settings")
    p.reload()
    expect(p.get_by_label("Tutor personality")).to_have_value("Curious")
    p.set_viewport_size({"width": 390, "height": 844})
    for name in [
        "Today",
        "Practice",
        "Lessons",
        "Conversation",
        "Level tests",
        "Progress",
        "My library",
        "Settings",
    ]:
        click(name)
        assert p.evaluate("document.documentElement.scrollWidth <= innerWidth"), name
    p.goto(base + "/admin/")
    expect(p.get_by_text("Users", exact=True).first).to_be_visible()
    p.goto(base)
    click("Sign out")
    expect(p.get_by_label("Username")).to_be_visible()
    assert not errors, errors
    browser.close()


def main():
    with tempfile.TemporaryDirectory() as temp:
        secret = secrets.token_urlsafe(32)
        os.environ.update(
            DJANGO_SETTINGS_MODULE="config.settings",
            SECRET_KEY=secrets.token_hex(32),
            AI_MODEL="",
            TRANSCRIBE_MODEL="",
            DJANGO_SUPERUSER_PASSWORD=secret,
            DATABASE_URL="sqlite:///" + temp + "/browser.sqlite3",
            ALLOWED_HOSTS="127.0.0.1",
            HTTPS="0",
        )
        assert Path("frontend/dist/index.html").exists(), "Build the frontend first"
        from config import settings

        settings.STATIC_ROOT = Path(temp) / "static"
        import django

        django.setup()
        from django.core.management import call_command
        from django.contrib.auth.models import User

        call_command("migrate", verbosity=0, interactive=False)
        call_command("collectstatic", verbosity=0, interactive=False)
        User.objects.create_superuser("learner", "", secret)
        # Rebuild middleware after collecting the static assets.
        from django.core.wsgi import get_wsgi_application

        with make_server("127.0.0.1", 0, get_wsgi_application()) as server:
            Thread(target=server.serve_forever, daemon=True).start()
            try:
                with sync_playwright() as pw:
                    check(pw, secret, f"http://127.0.0.1:{server.server_port}")
            finally:
                server.shutdown()
        print("Browser smoke test passed")


if __name__ == "__main__":
    main()
