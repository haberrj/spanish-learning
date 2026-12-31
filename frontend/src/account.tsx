import { useState } from "react";
import { api, useStudio, Title, RecordVoice, Audio } from "./core";
import { Appearance, Form, Input, translate as t, Row } from "./shared";

export function Access({
  signIn,
  error,
  busy,
  registration,
}: {
  signIn: (v: Row) => void;
  error: string;
  busy: boolean;
  registration: boolean;
}) {
  const [intent, token] = location.hash.slice(1).split("=");
  const [mode, show] = useState(
    ["reset", "verify"].includes(intent) ? intent : "login",
  );
  const [message, set] = useState("");
  const labels: Row = {
    login: t("Sign in"),
    verify: "Verify email",
    register: "Create account",
    forgot: "Send reset link",
    reset: "Set password",
  };
  return (
    <main className="login">
      <div className="poster">
        <div className="brand">Rumbo</div>
        <h1>
          Un día
          <br />a la vez.
        </h1>
        <p>One day at a time.</p>
      </div>
      <div className="access">
        <div>
          <div className="eyebrow">Language studio</div>
          <h1>{mode === "login" ? "¡Bienvenido!" : labels[mode]}</h1>
          <p>
            Practice Spanish or Hebrew with daily lessons and conversations.
          </p>
          <Form
            key={mode}
            label={labels[mode]}
            submit={async (d) => {
              if (busy) return;
              if (mode === "login") {
                signIn(d);
                return;
              }
              try {
                const r = await api("v1/account/" + mode, { ...d, token });
                set(r.detail);
                history.replaceState(null, "", "/");
                show("login");
              } catch (e) {
                set((e as Error).message);
              }
            }}
          >
            {["register", "login"].includes(mode) && (
              <Input name="username" label={t("Username")} />
            )}
            {["register", "forgot"].includes(mode) && (
              <Input type="email" name="email" label="Email" />
            )}
            {mode === "register" && (
              <input name="company" hidden tabIndex={-1} autoComplete="off" />
            )}
            {["register", "login", "reset", "verify"].includes(mode) && (
              <label>
                {t("Password")}
                <input
                  type="password"
                  name="password"
                  required
                  autoComplete={
                    mode === "login" ? "current-password" : "new-password"
                  }
                />
              </label>
            )}
            {["login", "reset"].includes(mode) && (
              <label>
                Authenticator code if enabled
                <input
                  name="otp"
                  inputMode="numeric"
                  autoComplete="one-time-code"
                />
              </label>
            )}
            {(message || error) && <p role="alert">{message || error}</p>}
          </Form>
          <div className="row">
            {(mode === "login"
              ? [...(registration ? ["register"] : []), "forgot"]
              : ["login"]
            ).map((k) => (
              <button
                className="link"
                key={k}
                onClick={() => {
                  show(k);
                  set("");
                }}
              >
                {k === "forgot" ? "Forgot password?" : labels[k]}
              </button>
            ))}
          </div>
          <a href="/about/">Privacy, terms &amp; provider information</a>
        </div>
      </div>
    </main>
  );
}

export function Security() {
  const { s, send, cookieSettings } = useStudio();
  const [key, set] = useState("");
  const opts: Row = {
    ai: "Enable AI requests, grading and provider fallback",
    audio: "Allow microphone, remote speech and pronunciation services",
    reminders: "Daily email reminder",
    weekly: "Weekly email report",
    streaks: "Display milestones and streaks",
  };
  return (
    <>
      <Appearance />
      <section className="card stack">
        <h2>Microphone &amp; playback</h2>
        <div className="row">
          <RecordVoice checkOnly />
          <Audio
            text={
              s.language === "he" ? "שלום, מה שלומך?" : "Hola, ¿cómo estás?"
            }
          />
        </div>
        <small>
          Check your input for eight seconds or play a sample. You can turn
          audio access off under Privacy &amp; notifications.
        </small>
      </section>
      <section className="card stack">
        <h2>Privacy &amp; notifications</h2>
        <div className="row">
          <button type="button" className="light" onClick={cookieSettings}>
            Cookie settings
          </button>
          <small>
            Learning analytics {s.cookies.choice?.analytics ? "on" : "off"}
            {s.cookies.advertising &&
              " · Sponsorship " + (s.cookies.choice?.ads ? "on" : "off")}
          </small>
        </div>
        <small>
          AI may send your recent conversation and answers to configured
          providers. Recordings pass to speech services and are discarded here.
          Saved transcripts remain until cleared.{" "}
          <a href="/about/">Read the privacy notice</a>.
        </small>
        {Object.keys(opts).map((k) => (
          <label key={k} className="row">
            <input
              type="checkbox"
              checked={!!s.account.options[k]}
              onChange={(e) => send("v1/do/privacy", { [k]: e.target.checked })}
            />
            {opts[k]}
          </label>
        ))}
        <small>
          Estimated AI cost today · {"$"}
          {Number(s.account.spend).toFixed(4)}{" "}
          {s.account.budget && " / $" + s.account.budget}. Unpriced routes may
          be excluded.
        </small>
        <Form label="Save budget" submit={(v) => send("v1/do/budget", v)}>
          <Input
            label="Daily USD budget · blank removes your cap"
            name="value"
            optional
            value={s.account.options.budget || ""}
          />
          <small>
            A cap blocks unpriced calls and reserves for expected maximum
            tokens. Use provider limits as well.
          </small>
        </Form>
        {s.recentCalls.map((r: Row) => (
          <label className="row" key={r.id}>
            Rate {r.purpose} · {new Date(r.created).toLocaleTimeString()}
            <select
              value={r.quality || ""}
              onChange={(e) =>
                send("v1/do/quality", { id: r.id, value: +e.target.value })
              }
            >
              <option disabled value="">
                Optional
              </option>
              {[1, 2, 3, 4, 5].map((x) => (
                <option key={x}>{x}</option>
              ))}
            </select>
          </label>
        ))}
      </section>
      <section className="card stack">
        <h2>Sign-in security</h2>
        <Form
          label="Confirm action"
          submit={(d) => {
            if (
              d.op === "erase" &&
              !confirm("Permanently erase your account and learning records?")
            )
              return;
            send("v1/do/" + d.op, d, (r) => {
              set(r.secret || "");
              if (!r.secret) location.reload();
            });
          }}
        >
          <label>
            Action
            <select name="op">
              <option value="revoke-sessions">Sign out other devices</option>
              <option value={s.account.mfa ? "disable-mfa" : "setup-mfa"}>
                {s.account.mfa ? "Disable" : "Set up"} authenticator
              </option>
              <option value="erase">Delete account</option>
            </select>
          </label>
          <Input
            name="current"
            type="password"
            label="Confirm account password"
          />
          {s.account.mfa && <Input name="otp" label="Authenticator code" />}
          <Input
            name="confirm"
            optional
            label="For deletion only, type DELETE"
          />
        </Form>
        {key && (
          <Form
            label="Activate MFA"
            submit={(d) => send("v1/do/confirm-mfa", d, () => set(""))}
          >
            <p>
              Enter this secret in your authenticator and verify the current
              code.
            </p>
            <code>{key}</code>
            <Input name="otp" label="Six-digit code" />
          </Form>
        )}
      </section>
    </>
  );
}
