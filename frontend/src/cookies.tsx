import { useEffect, useRef, useState } from "react";
import { SlidersHorizontal } from "lucide-react";
import { api, type State } from "./core";

export type Choices = { analytics: boolean; ads: boolean };
export type CookieState = {
  version: number;
  advertising: boolean;
  choice: Choices | null;
};

export function CookieFooter({ open }: { open: () => void }) {
  return (
    <footer className="cookie-footer">
      <button className="link" onClick={open}>
        Cookie settings
      </button>
      <a href="/about/#cookies">Privacy &amp; cookies</a>
      <a href="/health/status">Service status</a>
    </footer>
  );
}

export function Cookies({
  state,
  save,
  close,
}: {
  state: State;
  save: (s: State) => void;
  close: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const { version, advertising, choice } = state.cookies;
  const [values, change] = useState<Choices>(
    choice || { analytics: false, ads: false },
  );
  const [error, fail] = useState("");
  const [busy, wait] = useState(false);
  useEffect(() => {
    const node = dialog.current!;
    node.showModal();
    return () => node.close();
  }, []);
  async function submit(next: Choices) {
    if (busy) return;
    wait(true);
    fail("");
    try {
      await api("v1/cookies", { version, ...next });
      const fresh = await api("state");
      if (!fresh.cookies.choice)
        throw Error(
          "Your browser did not save your choice. Allow necessary cookies and try again.",
        );
      save(fresh);
    } catch (e) {
      fail((e as Error).message);
      wait(false);
    }
  }
  return (
    <dialog
      ref={dialog}
      aria-labelledby="cookie-heading"
      aria-describedby="cookie-description"
      className="cookie-dialog"
      onCancel={(e) => {
        e.preventDefault();
        if (choice && !busy) close();
      }}
    >
      <div className="eyebrow row">
        <SlidersHorizontal size={17} aria-hidden="true" />
        Rumbo · Privacy
      </div>
      <h2 id="cookie-heading">Cookie settings</h2>
      <p id="cookie-description">
        Necessary cookies keep you signed in, protect requests and remember your
        choices for 180 days. You can change them anytime in the footer.
      </p>
      <fieldset className="stack">
        <legend>Optional choices</legend>
        <label className="cookie-choice">
          <input
            type="checkbox"
            checked={values.analytics}
            onChange={(e) => change({ ...values, analytics: e.target.checked })}
          />
          <span>
            Learning analytics
            <small>
              Include new learning activity in aggregate reports when signed in.
            </small>
          </span>
        </label>
        {advertising && (
          <label className="cookie-choice">
            <input
              type="checkbox"
              checked={values.ads}
              onChange={(e) => change({ ...values, ads: e.target.checked })}
            />
            <span>
              Sponsor messages
              <small>
                Show occasional sponsored text without third-party tracking.
              </small>
            </span>
          </label>
        )}
      </fieldset>
      <p>
        <small>
          {state.name
            ? "These choices also update this account."
            : "We’ll ask again after sign-in if your account choices differ."}{" "}
          AI and microphone access stay separate.{" "}
          <a href="/about/#cookies" target="_blank" rel="noreferrer">
            Privacy and cookie notice
          </a>
        </small>
      </p>
      <div className="cookie-actions">
        <button
          disabled={busy}
          onClick={() => submit({ analytics: false, ads: false })}
        >
          Reject nonessential
        </button>
        <button
          disabled={busy}
          onClick={() => submit({ analytics: true, ads: advertising })}
        >
          Accept all
        </button>
      </div>
      <button disabled={busy} className="light" onClick={() => submit(values)}>
        Save choices
      </button>
      {choice && (
        <button className="link" disabled={busy} onClick={close}>
          Cancel
        </button>
      )}
      {error && <p role="alert">{error}</p>}
    </dialog>
  );
}
