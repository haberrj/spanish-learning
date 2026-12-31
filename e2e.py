"""Browser smoke test. Run after building the frontend and installing Playwright."""

import base64
import json
import os
import secrets
import shutil
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from wsgiref.simple_server import make_server

from playwright.sync_api import expect, sync_playwright


class FixtureAI(BaseHTTPRequestHandler):
    """Serve two local provider protocols so the browser test never needs a key."""

    def do_POST(self):
        raw = self.rfile.read(int(self.headers["Content-Length"]))
        data = {} if self.path == "/v1/audio/transcriptions" else json.loads(raw)
        if self.headers.get("Authorization"):
            self.send_error(403)
            return
        if self.path == "/v1/audio/transcriptions":
            if not all(
                token in raw
                for token in (b"audio/wav", b"RIFF", b"WAVEfmt ", b"local-mic")
            ):
                self.send_error(400)
                return
            result = {"text": "Grabé un mensaje."}
        elif self.path == "/v1/chat/completions" and data["model"] == "local-tutor":
            message = json.loads(data["messages"][-1]["content"])["message"]
            if data.get("stream"):
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                self.wfile.write(
                    b'data: {"choices":[{"delta":{"content":"Muy bien."}}]}\n\ndata: [DONE]\n\n'
                )
                return
            reply = (
                "¿Te gusta cocinar?"
                if message == "Start the conversation."
                else "¿Qué plato preparaste?"
            )
            result = {
                "choices": [{"message": {"content": json.dumps({"reply": reply})}}]
            }
        elif self.path == "/v1/responses" and data["model"] == "grammar-review":
            result = {
                "status": "completed",
                "output": [
                    {
                        "type": "message",
                        "content": [
                            {
                                "type": "output_text",
                                "text": json.dumps({"correction": "Cociné una sopa."}),
                            }
                        ],
                    }
                ],
            }
        else:
            self.send_error(400)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(result).encode())


def check(playwright, password, base):
    # Full Chromium in CI uses the real browser permission system. The optional
    # headless-shell binary has no permission UI, so it requires a test adapter.
    shell = os.getenv("RUMBO_TEST_SHELL") == "1"
    flags = ["--use-fake-device-for-media-stream"]
    if shell:
        flags.append("--use-fake-ui-for-media-stream")
    browser = playwright.chromium.launch(
        executable_path=os.getenv("CHROMIUM_BIN") or None,
        channel=None if shell else "chromium",
        args=flags,
    )
    p = browser.new_page(
        reduced_motion="reduce", viewport={"width": 1366, "height": 920}
    )
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.set_default_timeout(10000)
    accessibility = p.context.new_cdp_session(p)
    accessibility.send("Accessibility.enable")

    def check_screen_reader(route):
        # Inspect Chromium's accessibility tree, independently of the visible DOM.
        expect(p).to_have_title(route + " · Rumbo")
        expect(p.get_by_role("main", name=route, exact=True)).to_be_visible()
        nodes = accessibility.send("Accessibility.getFullAXTree")["nodes"]
        exposed = [
            (node["role"]["value"], node.get("name", {}).get("value", ""))
            for node in nodes
            if not node["ignored"]
        ]
        for item in (
            ("main", route),
            ("button", "Settings"),
            ("button", "Skip to content"),
        ):
            assert item in exposed, (route, item)
        assert any(role == "heading" and text.strip() for role, text in exposed)
        assert not any(role == "button" and not text.strip() for role, text in exposed)

    # Provide repeatable microphone input in CI. No external speech requests.
    p.add_init_script("""if (navigator.mediaDevices) {
      const open = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
      window.micStreams=[];
      navigator.mediaDevices.getUserMedia=async (opts)=>{
        window.micUserGesture=navigator.userActivation.isActive;
        if(window.shellDenied)throw new DOMException("Test denied","NotAllowedError");
        const stream=await open(opts);
        window.micStreams.push(stream);
        return stream;
      };
    }
    window.SpeechRecognition=class {
      start(){
        window.heardLanguage=this.lang;
        this.onresult({results:[[{transcript:"reservamos"}]]});
        this.onend();
      }
      abort(){}
    };""")
    p.goto(base)

    def click(name):
        p.get_by_role("button", name=name, exact=True).first.click()
        p.locator(".working").wait_for(state="hidden")

    dialog = p.get_by_role("dialog", name="Cookie settings")
    expect(dialog).to_be_visible()
    expect(dialog.get_by_role("checkbox")).not_to_be_checked()
    p.keyboard.press("Escape")
    expect(dialog).to_be_visible()
    p.set_viewport_size({"width": 360, "height": 740})
    assert p.evaluate(
        "document.querySelector('dialog').scrollWidth<=document.querySelector('dialog').clientWidth"
    )
    click("Accept all")
    expect(dialog).not_to_be_visible()
    p.reload()
    p.get_by_label("Username").wait_for()
    expect(dialog).not_to_be_visible()
    click("Cookie settings")
    expect(dialog.get_by_role("checkbox")).to_be_checked()
    click("Reject nonessential")
    expect(dialog).not_to_be_visible()
    p.set_viewport_size({"width": 1366, "height": 920})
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
    assert p.evaluate("micStreams.length === 0")
    # Exercise the actual Chromium permission gate before granting the microphone.
    permission = (
        "async () => (await navigator.permissions.query({name:'microphone'})).state"
    )
    assert p.evaluate(permission) == "prompt"
    p.context.grant_permissions([], origin=base)
    if shell:
        p.evaluate("window.shellDenied=true")
    assert p.evaluate(permission) == "denied"
    click("Enable microphone")
    expect(p.get_by_role("alert")).to_contain_text("Microphone access is blocked")
    assert p.evaluate("micUserGesture && !micStreams.length")
    if shell:
        p.evaluate("window.shellDenied=false")
    p.context.grant_permissions(["microphone"], origin=base)
    assert p.evaluate(permission) == "granted"
    click("Enable microphone")
    expect(p.get_by_role("button", name="Speak", exact=True)).to_be_visible()
    assert p.evaluate(
        "micUserGesture && micStreams.length === 1 && !micStreams[0].active"
    )
    click("Speak")
    expect(p.get_by_label("Your response")).to_have_value("reservamos")
    assert p.evaluate(
        'heardLanguage==="es-MX" && micStreams.length===2 && micStreams.every(s=>!s.active)'
    )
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
    expect(p.locator("nav").get_by_role("button", name="Settings")).to_have_count(0)
    p.locator(".profile-link .initial").click()
    click("Cookie settings")
    expect(dialog.get_by_role("checkbox")).not_to_be_checked()
    dialog.get_by_role("checkbox").check()
    click("Save choices")
    expect(dialog).not_to_be_visible()
    expect(p.get_by_text("Learning analytics on", exact=True)).to_be_visible()
    p.locator("footer").get_by_role("button", name="Cookie settings").click()
    click("Reject nonessential")
    expect(dialog).not_to_be_visible()
    expect(p.get_by_text("Learning analytics off", exact=True)).to_be_visible()
    if shutil.which("espeak-ng"):
        p.evaluate("""() => {
          Object.defineProperty(window,"speechSynthesis",{value:undefined,configurable:true});
          const play=HTMLMediaElement.prototype.play;
          HTMLMediaElement.prototype.play=function(){
            this.addEventListener("playing",()=>{window.played=this.duration});
            return play.call(this);
          };
        }""")
        with p.expect_response("**/api/v1/local-speech") as response:
            click("Play audio")
        assert response.value.ok
        p.wait_for_function("window.played>0 && Number.isFinite(window.played)")
    click("Check microphone")
    expect(p.get_by_role("meter")).to_be_visible()
    click("Stop")
    assert p.evaluate("micStreams.every(s=>!s.active)")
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
    click("Today")
    profile = p.locator(".profile-link")
    expect(profile).to_be_visible()
    expect(profile).to_have_accessible_name("Settings")
    profile.focus()
    p.keyboard.press("Enter")
    expect(p.get_by_role("heading", name="Settings", exact=True)).to_be_visible()
    expect(p.get_by_role("button", name="Check microphone")).to_be_visible()
    click("Trainers")
    p.get_by_label("Front", exact=True).fill("un café")
    p.get_by_label("Back", exact=True).fill("a coffee")
    click("Add one phrase")
    expect(p.get_by_text("un café", exact=True)).to_be_visible()
    click("Reveal")
    click("Good")
    expect(p.get_by_text("Saved", exact=True)).to_be_visible()
    click("Verbs")
    expect(p.get_by_role("heading", name="Conjugation")).to_be_visible()
    p.get_by_role("combobox", name="Verb", exact=True).select_option("hacer")
    p.get_by_role("combobox", name="Tense", exact=True).select_option("Future")
    p.get_by_label("yo · hacer").fill("haré")
    click("Check form")
    expect(p.get_by_text("Correct", exact=True)).to_be_visible()
    click("Phrases")
    expect(p.get_by_text("¿Puedes hablar un poco más despacio?")).to_be_visible()
    click("Show meaning")
    expect(p.get_by_text("Can you speak a little more slowly?")).to_be_visible()
    click("Next phrase")
    expect(p.get_by_text("Can you say it again?")).to_have_count(0)
    click("Save phrase")
    expect(p.get_by_text("1 card added")).to_be_visible()
    click("Save all 8")
    expect(p.get_by_text("7 cards added")).to_be_visible()
    click("Cards")
    p.get_by_role("combobox", name="Deck", exact=True).select_option("Conversation")
    expect(p.get_by_text("¿Lo puedes decir otra vez?")).to_be_visible()
    click("Listening")
    click("Classes")
    click("Manage")
    p.get_by_label("School name").fill("Test club")
    p.get_by_label("Seat limit").fill("5")
    click("Create school")
    p.get_by_label("Class title").fill("Wednesday")
    click("Create class")
    expect(p.get_by_text("Test club · Wednesday")).to_be_visible()
    click("Studio")
    p.get_by_label("Course title").fill("Small talk")
    p.get_by_label("Learning objective").fill("Greet a friend")
    p.get_by_label("Source and permission").fill("Original")
    p.get_by_label("Lesson text").fill("Buenos días")
    p.get_by_label("Question", exact=True).fill("Buenos ___")
    p.get_by_label("Accepted answer").fill("días")
    p.get_by_label("I reviewed").check()
    click("Save private revision")
    expect(p.get_by_text("Small talk · private")).to_be_visible()
    click("Help")
    click("Operations")
    click("Run report")
    expect(p.get_by_text("Export report")).to_be_visible()
    p.set_viewport_size({"width": 1280, "height": 920})
    click("Settings")
    p.get_by_role("combobox", name="Theme").select_option("dark")
    p.reload()
    expect(p.locator("html")).to_have_attribute("data-theme", "dark")
    expect(p.get_by_role("combobox", name="Theme")).to_have_value("dark")
    click("Today")
    p.get_by_role("button", name="Today", exact=True).focus()
    p.keyboard.press("Tab")
    expect(
        p.get_by_role("navigation").get_by_role("button", name="Practice", exact=True)
    ).to_be_focused()
    p.keyboard.press("Enter")
    expect(
        p.get_by_role("navigation").get_by_role("button", name="Practice", exact=True)
    ).to_have_attribute("aria-current", "page")
    expect(p.get_by_role("main")).to_be_focused()
    p.get_by_role("button", name="Skip to content").focus()
    p.keyboard.press("Enter")
    expect(p.get_by_role("main")).to_be_focused()
    findings = []
    p.evaluate(Path("frontend/node_modules/axe-core/axe.min.js").read_text())
    for theme in ("dark", "light"):
        p.evaluate(
            "(t)=>{localStorage.setItem('rumbo.theme',t);dispatchEvent(new Event('rumbo-theme'))}",
            theme,
        )
        for page in (
            "Today",
            "Settings",
            "Trainers",
            "Classes",
            "Help",
            "Practice",
            "Lessons",
            "Conversation",
            "Progress",
            "My library",
            "Level tests",
            "Operations",
        ):
            click(page)
            p.locator("main h1").first.wait_for()
            check_screen_reader(page)
            violations = p.evaluate(
                """async()=> (await axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21aa']}})).violations.map(v=>[v.id,v.nodes.slice(0,15).map(n=>[n.target,n.failureSummary])])"""
            )
            if violations:
                findings.append((theme, page, violations))
            assert p.evaluate("document.documentElement.scrollWidth <= innerWidth"), (
                page
            )
            if page == "Today":
                click("Cookie settings")
                expect(dialog).to_be_visible()
                violations = p.evaluate(
                    """async()=> (await axe.run(document.querySelector('dialog'),{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21aa']}})).violations.map(v=>v.id)"""
                )
                if violations:
                    findings.append((theme, "cookie dialog", violations))
                if os.getenv("SCREENSHOT_DIR"):
                    (
                        Path(os.environ["SCREENSHOT_DIR"]) / (theme + "-privacy.png")
                    ).write_bytes(p.screenshot())
                p.keyboard.press("Escape")
                expect(dialog).not_to_be_visible()
                # Compare the same view before and after a complete theme
                # round trip. Fixed layout and paint checks detect regressions.
                p.mouse.move(0, 0)
                p.evaluate(
                    "() => {window.scrollTo(0,0); return document.fonts.ready.then(()=>true)}"
                )

                def view():
                    p.evaluate(
                        "() => new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve(true))))"
                    )
                    return p.screenshot(animations="disabled", caret="hide")

                def paint():
                    return p.evaluate("""() => [getComputedStyle(document.documentElement).backgroundColor,
                    getComputedStyle(document.querySelector('.card')).backgroundColor,
                    getComputedStyle(document.querySelector('nav .selected')).backgroundColor]""")

                baseline = paint()
                shot = view()
                for selected in ("light" if theme == "dark" else "dark", theme):
                    p.evaluate(
                        "(t)=>{localStorage.setItem('rumbo.theme',t);dispatchEvent(new Event('rumbo-theme'))}",
                        selected,
                    )
                    assert (paint() == baseline) == (selected == theme)
                restored = view()
                if restored != shot:
                    # Chromium can round anti-aliased edges by a few channel
                    # values between paints. Compare decoded pixels, not PNG bytes.
                    changed = p.evaluate(
                        """async images=>{
                      const frames=await Promise.all(images.map(async encoded=>{
                        const bytes=Uint8Array.from(atob(encoded), c=>c.charCodeAt(0));
                        const bitmap=await createImageBitmap(new Blob([bytes],{type:"image/png"}));
                        const ctx=new OffscreenCanvas(bitmap.width,bitmap.height).getContext("2d");
                        ctx.drawImage(bitmap,0,0);
                        return ctx.getImageData(0,0,bitmap.width,bitmap.height).data;
                      }));
                      let count=0;
                      for(let i=0;i<frames[0].length;i+=4){
                        for(let c=i;c<i+3;c++)if(Math.abs(frames[0][c]-frames[1][c])>4){count++;break}
                      }
                      return count;
                    }""",
                        [base64.b64encode(img).decode() for img in (shot, restored)],
                    )
                    assert changed < 50, f"Theme round trip changed {changed} pixels."
                if theme == "dark":
                    dark = shot
                else:
                    assert shot != dark
                if os.getenv("SCREENSHOT_DIR"):
                    (Path(os.environ["SCREENSHOT_DIR"]) / (theme + ".png")).write_bytes(
                        shot
                    )
    p.set_viewport_size({"width": 390, "height": 844})
    for route in ("Today", "Settings", "Conversation", "Trainers", "Classes"):
        click(route)
        p.locator("main h1").first.wait_for()
        check_screen_reader(route)
        issues = p.evaluate(
            """async()=> (await axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21aa']}})).violations.map(v=>v.id)"""
        )
        if issues:
            findings.append(("mobile", route, issues))
    click("Settings")
    p.get_by_role("combobox", name="Interface").select_option("he")
    expect(p.locator("html")).to_have_attribute("dir", "rtl")
    expect(p.locator(".profile-link")).to_have_accessible_name("הגדרות")
    p.get_by_role("combobox", name="ממשק").select_option("en")
    expect(p.locator("html")).to_have_attribute("dir", "ltr")
    print("Axe findings", findings, flush=True)
    assert not findings
    p.goto(base + "/static/offline.html")
    p.get_by_label("Local passphrase").fill("a test passphrase")
    click("Download")
    expect(p.get_by_role("status")).to_contain_text("Saved.")
    p.context.set_offline(True)
    p.reload()
    p.get_by_label("Local passphrase").fill("a test passphrase")
    click("Unlock")
    expect(p.get_by_role("status")).to_contain_text("Unlocked.")
    click("Reveal")
    click("Easy")
    expect(p.get_by_text("1 reviews waiting to sync.")).to_be_visible()
    p.context.set_offline(False)
    click("Sync reviews")
    expect(p.get_by_role("status")).to_contain_text("Synchronized.")
    p.goto(base + "/admin/")
    expect(p.get_by_text("Users", exact=True).first).to_be_visible()
    p.set_viewport_size({"width": 1366, "height": 920})
    for provider, model, protocol, task in [
        ("ollama", "local-tutor", "chat", "conversation"),
        ("second", "grammar-review", "responses", "correction"),
        ("second", "local-mic", "transcription", "transcription"),
    ]:
        p.goto(base + "/admin/study/aimodel/add/")
        p.locator("#id_provider").select_option(provider)
        p.locator("#id_model").fill(model)
        p.locator("#id_protocol").select_option(protocol)
        p.locator('input[name="_save"]').click()
        expect(p.locator(".success")).to_be_visible()
        p.goto(base + "/admin/study/taskroute/" + task + "/change/")
        p.locator("#id_mode").select_option("custom")
        p.locator("#id_primary").select_option(
            label=f"{provider} / {model} ({protocol})"
        )
        p.locator('input[name="_save"]').click()
        expect(p.locator(".success")).to_be_visible()
    p.goto(base)
    click("Conversation")
    click("Start conversation")
    expect(p.get_by_text("¿Te gusta cocinar?")).to_be_visible()
    click("Speak")
    expect(p.get_by_text("Listening…", exact=True)).to_be_visible()
    # Record enough synthetic device audio to exercise the actual WAV encoder.
    p.wait_for_timeout(900)
    click("Stop")
    expect(p.get_by_label("Message")).to_have_value("Grabé un mensaje.")
    assert p.evaluate("micStreams.length>0 && micStreams.every(s=>!s.active)")
    p.get_by_label("Message").fill("Ayer cocino una sopa.")
    click("Send")
    expect(p.get_by_text("¿Qué plato preparaste?")).to_be_visible()
    p.get_by_text("Live voice", exact=False).first.click()
    p.locator("details[open]").get_by_role("button", name="Speak", exact=True).click()
    expect(p.get_by_text("Listening…", exact=True)).to_be_visible()
    click("Interrupt")
    assert p.evaluate("micStreams.every(s=>!s.active)")
    click("Speak")
    expect(p.get_by_text("Listening…", exact=True)).to_be_visible()
    p.wait_for_timeout(900)
    click("Stop")
    expect(p.get_by_text("Muy bien.", exact=True)).to_be_visible()
    click("Interrupt")
    click("Wrap up")
    expect(p.get_by_text("Cociné una sopa.")).to_be_visible()
    p.goto(base + "/admin/study/usage/")
    for model in ["local-tutor", "grammar-review", "local-mic"]:
        expect(p.get_by_text(model, exact=True).first).to_be_visible()
    p.goto(base)
    click("Sign out")
    expect(p.get_by_label("Username")).to_be_visible()
    assert not errors, errors
    browser.close()


def main():
    with (
        tempfile.TemporaryDirectory() as temp,
        ThreadingHTTPServer(("127.0.0.1", 0), FixtureAI) as provider,
    ):
        url = f"http://127.0.0.1:{provider.server_port}/v1"
        secret = secrets.token_urlsafe(32)
        os.environ.update(
            DJANGO_SETTINGS_MODULE="config.settings",
            SECRET_KEY=secrets.token_hex(32),
            AI_MODEL="",
            SPEECH_MODEL="",
            OLLAMA_URL=url,
            OPENAI_API_KEY="",
            MISTRAL_API_KEY="",
            AI_EXTRA_PROVIDERS=json.dumps({"second": {"url": url}}),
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
        from django.contrib.auth.models import User
        from django.core.management import call_command

        call_command("migrate", verbosity=0, interactive=False)
        call_command("collectstatic", verbosity=0, interactive=False)
        from study.models import Account

        Account.objects.create(
            user=User.objects.create_superuser("learner", "", secret),
            settings={"ai": True},
        )
        # Rebuild middleware after collecting the static assets.
        from django.core.wsgi import get_wsgi_application

        with make_server("127.0.0.1", 0, get_wsgi_application()) as server:
            Thread(target=provider.serve_forever, daemon=True).start()
            Thread(target=server.serve_forever, daemon=True).start()
            try:
                with sync_playwright() as pw:
                    check(pw, secret, f"http://127.0.0.1:{server.server_port}")
            finally:
                server.shutdown()
                provider.shutdown()
        print("Browser smoke test passed")


if __name__ == "__main__":
    main()
