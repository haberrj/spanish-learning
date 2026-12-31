import { useState } from "react";
import { api, Title, useStudio } from "./core";
import { Form, Input, Row, useArea, download } from "./shared";
export function Help() {
  const { data, act, notice } = useArea("help");
  const { s, go } = useStudio();
  const [step, set] = useState(0);
  const tour = [
    [
      "Choose a language",
      "In Settings, pick a language, a regional variety and your daily goal. Review microphone and AI permissions.",
      "settings",
    ],
    [
      "Find a starting point",
      "Try a short test or set your starting band manually. Estimates are unofficial.",
      "tests",
    ],
    [
      "Start practising",
      "Use a guided lesson or create flashcards. Return to Today for reviews.",
      "lessons",
    ],
  ];
  return (
    <div className="stack">
      <Title title="Help & feedback" tag="Rumbo" />
      {notice}
      <section className="card stack">
        <small>Get started · {step + 1}/3</small>
        <h2>{tour[step][0]}</h2>
        <p>{tour[step][1]}</p>
        <div className="row">
          <button onClick={() => go(tour[step][2])}>Try it</button>
          <button className="light" onClick={() => set((step + 1) % 3)}>
            {step === 2 ? "Restart" : "Next"}
          </button>
        </div>
      </section>
      <div className="grid2">
        <section className="card stack">
          <h2>Contact support</h2>
          <Form label="Submit" submit={(v) => act(v.kind, v)}>
            <label>
              Category
              <select name="kind">
                <option value="support">Private support request</option>
                <option value="idea">Feature idea</option>
              </select>
            </label>
            <label>
              Message · exclude secrets and student information
              <textarea name="text" required />
            </label>
            <small>
              Only a moderator’s summary of a feature idea can appear publicly.
            </small>
          </Form>
          {data.cases?.map((c: Row) => (
            <details key={c.id}>
              <summary>
                {c.kind} · {c.closed ? "Answered" : "Open"}
              </summary>
              <p>{c.text}</p>
              {c.target && <small>Reference · {c.target}</small>}
              <p>{c.reply}</p>
              {!c.closed &&
                (c.kind === "support"
                  ? s.account.support
                  : s.account.moderator) && (
                  <Form
                    label="Resolve"
                    submit={(d) => act("resolve", { ...d, id: c.id })}
                  >
                    <Input
                      name="reply"
                      label={
                        c.kind === "idea"
                          ? "Public summary · remove identifying details"
                          : "Private response"
                      }
                    />
                  </Form>
                )}
            </details>
          ))}
        </section>
        <section className="card stack">
          <h2>What’s new</h2>
          {data.announcements?.map((r: Row) => (
            <div key={r.created}>
              <b>{r.title}</b>
              <p>{r.message}</p>
            </div>
          ))}
          <p>Try language switching, personal decks and class invitations.</p>
          {data.ideas?.map((r: Row) => (
            <div className="line" key={r.id}>
              <p>{r.reply}</p>
              <button onClick={() => act("vote", { id: r.id })}>
                Vote · {r.count}
              </button>
              <button
                className="link"
                onClick={() => act("vote", { id: r.id, remove: true })}
              >
                Withdraw
              </button>
            </div>
          ))}
          <a href="/health/status">Service status</a>
          <a href="/about/">Privacy and terms</a>
        </section>
      </div>
    </div>
  );
}
function Moderation() {
  const { data, notice, act } = useArea("moderation");
  return (
    <section className="card stack">
      <h2>Moderation</h2>
      {notice}
      {data.reviews &&
        [
          ...data.listings,
          ...data.reviews.map((v: Row) => ({ ...v, kind: "review" })),
        ].map((r: Row) => (
          <details key={r.id}>
            <summary>{r.lesson?.title || r.text}</summary>
            <pre>{JSON.stringify(r, null, 2)}</pre>
            <div className="row">
              {[true, false].map((approve) => (
                <button
                  key={String(approve)}
                  onClick={() =>
                    act("moderate", { id: r.id, kind: r.kind, approve })
                  }
                >
                  {approve ? "Approve" : "Block"}
                </button>
              ))}
            </div>
          </details>
        ))}
      {data.orders?.map((o: Row) => (
        <details key={o.id}>
          <summary>Order · {o.id}</summary>
          {o.revision__title} · {o.amount} {o.currency} minor units
          <button
            onClick={() =>
              confirm("Request full refund?") && act("refund", { id: o.id })
            }
          >
            Issue refund
          </button>
        </details>
      ))}
    </section>
  );
}
export function Operations() {
  const { s } = useStudio();
  const [report, set] = useState<Row>(),
    [error, fail] = useState("");
  return (
    <div className="stack">
      <Title title="Operations" tag="Restricted" />
      {s.account.analytics && (
        <section className="card stack">
          <h2>Analytics</h2>
          <small>
            Learning statistics include opted-in users. Small groups are hidden.
            Sales and paid invoices show gross amounts in minor currency units.
            Select All to include subscriptions. Progress compares each
            learner’s first and last completed estimates for a skill in this
            period. AI cost estimates exclude unpriced calls.
          </small>
          <Form
            label="Run report"
            submit={async (d) => {
              try {
                fail("");
                set(
                  await api(
                    "v1/metrics?" +
                      new URLSearchParams(
                        Object.entries(d).filter(([, v]) => v),
                      ),
                  ),
                );
              } catch (e) {
                fail((e as Error).message);
              }
            }}
          >
            <div className="grid3">
              <Input name="from" label="From" type="date" optional />
              <Input name="to" label="To" type="date" optional />
              <label>
                Language
                <select name="language">
                  <option value="">All</option>
                  {Object.entries(s.languages).map(([k, v]) => (
                    <option key={k} value={k}>
                      {v}
                    </option>
                  ))}
                </select>
              </label>
            </div>
          </Form>
          {error && <p role="alert">{error}</p>}
          {report && (
            <>
              <div className="grid3">
                {Object.entries(report)
                  .filter(([, v]) => v === null || typeof v !== "object")
                  .map(([k, v]) => (
                    <section className="card" key={k}>
                      <small>{k}</small>
                      <h2>{String(v ?? "—")}</h2>
                    </section>
                  ))}
              </div>
              {Object.entries(report)
                .filter(([, v]) => v && typeof v === "object")
                .map(([k, v]) => (
                  <details key={k}>
                    <summary>{k}</summary>
                    {(Array.isArray(v) ? v : [v]).map((r: Row, i: number) => (
                      <div className="line" key={i}>
                        {Object.entries(r).map(([key, value]) => (
                          <div key={key}>
                            <small>{key}</small>
                            {String(value ?? "—")}
                          </div>
                        ))}
                      </div>
                    ))}
                  </details>
                ))}
              <button
                onClick={() =>
                  download("rumbo-report.json", JSON.stringify(report, null, 2))
                }
              >
                Export report
              </button>
            </>
          )}
        </section>
      )}
      {s.account.moderator && <Moderation />}
    </div>
  );
}
