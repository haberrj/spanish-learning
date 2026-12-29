import { useState } from "react";
import { Check, Trash2, Pencil, Bookmark } from "lucide-react";
import {
  Title,
  RecordData,
  skills,
  useStudio,
  cap,
  label,
  Field,
  bands,
  Meter,
  date,
  Activity,
  Next,
} from "./core";
import { Review } from "./practice";
function History({ a }: { a: Activity }) {
  const { send, s } = useStudio();
  const text = (
    a.prompt +
    " — " +
    a.answer +
    " · " +
    (a.feedback.correction || a.feedback.explanation || "")
  ).slice(0, 600);
  return (
    <details>
      <summary>
        {date(a.created)} · {cap(a.skill)} · {a.topic}{" "}
        <strong>
          {a.assisted
            ? "Assisted"
            : a.score == null
              ? "Practice"
              : Math.round(a.score * 100) + "%"}
        </strong>
      </summary>
      <p>{a.prompt}</p>
      <div className="passage">{a.answer}</div>
      <b>{a.feedback.correction}</b>
      <p>{a.feedback.explanation}</p>
      <button
        className="light"
        disabled={s.notes.some((n) => n.text === text)}
        onClick={() => send("note", { text })}
      >
        <Bookmark size={15} />
        Save to library
      </button>
    </details>
  );
}
export function Progress() {
  const { s, go } = useStudio();
  const [skill, choose] = useState("reading"),
    [filter, show] = useState("All");
  const values = s.history.filter((a) => a.snapshot[skill] != null).reverse();
  const filtered = s.history.filter(
    (a) =>
      filter === "All" ||
      filter === a.skill ||
      (filter === "Mistakes" && a.score != null && a.score < 0.75),
  );
  const samples = s.history.filter(
    (a) => a.skill === skill && a.item !== "conversation",
  );
  const scores = values.map((a) => a.snapshot[skill]);
  const peak = scores.length ? Math.max(...scores) : 0;
  return (
    <>
      <Title title="Progress" tag="Your Spanish journey">
        <button onClick={() => go("tests")}>
          Take a test <Next />
        </button>
      </Title>
      <div className="stack">
        <div className="grid3">
          {[
            ["CEFR estimate", label(s.level)],
            ["Total XP", s.xp],
            ["Activities", s.count],
          ].map(([k, v]) => (
            <div key={k} className="card">
              <small>{k}</small>
              <h2>{v}</h2>
            </div>
          ))}
        </div>
        <section className="card stack">
          <div className="row spread">
            <div>
              <h2>Skill history</h2>
              <small>
                {s.samples[skill] || 0} independent scored responses ·{" "}
                {(s.samples[skill] || 0) < 5
                  ? "Early estimate"
                  : "Practice record"}
              </small>
            </div>
            <Field
              label="Skill"
              value={skill}
              options={skills.map((k) => [k, cap(k)])}
              onChange={choose}
            />
          </div>
          <div className="row spread">
            <strong>{label(s.scores[skill])}</strong>
            <small>Recent best · {peak ? label(peak) : "—"}</small>
          </div>
          <Meter value={(s.scores[skill] || 0) / 6.9} />
          {scores.length >= 2 ? (
            <>
              <svg
                className="graph"
                viewBox="0 0 640 130"
                preserveAspectRatio="none"
                aria-label={skill + " score history"}
                role="img"
              >
                <polyline
                  points={scores
                    .map((v, i) =>
                      [(i * 640) / (scores.length - 1), 120 - v * 16].join(","),
                    )
                    .join(" ")}
                  fill="none"
                  stroke="#19766a"
                  strokeWidth="3"
                  vectorEffect="non-scaling-stroke"
                />
              </svg>
              <div className="row spread">
                <small>
                  {date(values[0].created)} · {label(scores[0])}
                </small>
                <small>
                  {date(values.at(-1)!.created)} · {label(scores.at(-1))}
                </small>
              </div>
            </>
          ) : (
            <p>Complete more activities to chart your progress.</p>
          )}
          <small>
            Last 250 activities. XP tracks effort. Level estimates change with
            independent work and tests. The overall estimate needs all four
            skills.
          </small>
          {samples.length > 1 && ["speaking", "writing"].includes(skill) && (
            <div className="grid2">
              {[samples.at(-1)!, samples[0]].map((a, i) => (
                <div key={i} className="passage">
                  <small>
                    {i ? "Latest" : "Earlier"} · {date(a.created)}
                  </small>
                  {a.answer}
                </div>
              ))}
            </div>
          )}
        </section>
        <Review />
        {!!s.tests.length && (
          <section className="card">
            <h2>Level tests</h2>
            {s.tests.map((t) => (
              <div className="line" key={t.created}>
                <div>
                  {date(t.created)} · {cap(t.mode)}
                  <small>
                    {Object.entries(t.result.scores as Record<string, number>)
                      .map(([k, v]) => cap(k) + " " + v.toFixed(1))
                      .join(" · ")}
                  </small>
                </div>
                <b>{label(t.result.level)}</b>
              </div>
            ))}
          </section>
        )}
        <section className="card">
          <div className="row spread">
            <h2>Recent activity</h2>
            <Field
              label="Show"
              value={filter}
              options={["All", "Mistakes", ...skills, "vocabulary"]}
              onChange={show}
            />
          </div>
          {filtered.length ? (
            filtered.map((a) => <History key={a.id} a={a} />)
          ) : (
            <p>No activities yet.</p>
          )}
        </section>
      </div>
    </>
  );
}
export function Library() {
  const { s, send, start } = useStudio();
  const [kind, pick] = useState("saved"),
    [text, set] = useState(""),
    [id, edit] = useState<number>();
  function clear() {
    edit(undefined);
    set("");
  }
  return (
    <>
      <Title title="My library" tag="Words, notes & memories">
        <a href="/api/export">Export my data</a>
      </Title>
      <div className="stack">
        <div className="row">
          {[
            ["saved", "Saved items"],
            ["class", "Teacher notes"],
            ["memory", "Tutor memory"],
          ].map(([key, l]) => (
            <button
              key={key}
              className={kind === key ? "" : "light"}
              onClick={() => {
                pick(key);
                clear();
              }}
            >
              {l}
            </button>
          ))}
        </div>
        {kind === "memory" && (
          <div className="notice">
            {!s.capabilities.memory
              ? "Tutor memory is disabled by the administrator."
              : s.prefs.memory
                ? "Memory is on. The tutor can use your 15 latest confirmed memories. Approve only details you want to share."
                : "Memory is off. Enable it in Settings to use confirmed preferences in conversations."}{" "}
            Avoid sensitive information.
          </div>
        )}
        <section className="card stack">
          <label>
            {id ? "Edit" : "New"}{" "}
            {kind === "memory"
              ? "personal preference"
              : kind === "class"
                ? "class note"
                : "saved item"}
            <textarea
              value={text}
              maxLength={600}
              onChange={(e) => set(e.target.value)}
            />
          </label>
          <div className="row">
            <button
              disabled={!text.trim()}
              onClick={() => send("note", { kind, text, id }, clear)}
            >
              Save
            </button>
            {id && (
              <button className="light" onClick={clear}>
                Cancel
              </button>
            )}
          </div>
        </section>
        {s.notes
          .filter((n) => n.kind === kind)
          .map((n) => (
            <div className="card stack" key={n.id}>
              <div>
                <small>
                  {date(n.updated)} ·{" "}
                  {n.source === "manual"
                    ? "Added by you"
                    : n.confirmed
                      ? "Confirmed"
                      : "Suggested · awaiting approval"}
                </small>
                <p>{n.text}</p>
              </div>
              <div className="row">
                {!n.confirmed && (
                  <button
                    onClick={() => send("note", { id: n.id, text: n.text })}
                  >
                    <Check size={16} />
                    Approve
                  </button>
                )}
                {kind !== "memory" && (
                  <button
                    className="light"
                    onClick={() =>
                      start({
                        skill: "journal",
                        prompt:
                          "Write a paragraph using this material: " + n.text,
                      })
                    }
                  >
                    Practice writing
                  </button>
                )}
                <button
                  className="light"
                  onClick={() => {
                    edit(n.id);
                    set(n.text);
                    window.scrollTo(0, 0);
                  }}
                >
                  <Pencil size={15} />
                  Edit
                </button>
                <button
                  className="link"
                  onClick={() => {
                    if (confirm("Delete this item?"))
                      send("note", { id: n.id, delete: true }, clear);
                  }}
                >
                  <Trash2 size={16} />
                  Delete
                </button>
              </div>
            </div>
          ))}
      </div>
    </>
  );
}
export function SettingsView() {
  const { s, send } = useStudio();
  const [c, change] = useState<RecordData>(s.prefs),
    [saved, done] = useState("");
  function update(k: string, v: any) {
    change({ ...c, [k]: v });
    done("");
  }
  const field = (k: string, l: string, list?: (string | string[])[]) =>
    list ? (
      <Field
        key={k}
        label={l}
        value={String(c[k])}
        options={list}
        onChange={(v) => update(k, typeof c[k] === "number" ? Number(v) : v)}
      />
    ) : (
      <label key={k}>
        {l}
        <input
          maxLength={400}
          value={c[k]}
          onChange={(e) => update(k, e.target.value)}
        />
      </label>
    );
  const levels = bands.slice(1).map((b, i) => [String(i + 1), b]);
  return (
    <>
      <Title title="Settings" tag="Make it yours" />
      <div className="stack">
        <section className="card stack">
          <h2>Learning plan</h2>
          <div className="grid2">
            {field("goal", "Learning goal")}
            {field("target", "Target level", levels)}
            {field("starting", "Starting point for unrated skills", levels)}
            {field(
              "daily",
              "Daily goal",
              ["20", "30", "50", "75", "100", "150", "200"].map((x) => [
                x,
                x + " XP",
              ]),
            )}
            {field("mode", "Practice difficulty", ["Adaptive", "Manual"])}
            {c.mode === "Manual" && field("fixed", "Practice level", levels)}
          </div>
          <small>
            Skill adjustments in CEFR bands. Adaptive practice starts near your
            estimate. Tests ignore these adjustments.
          </small>
          <div className="grid2">
            {skills.map((k) => (
              <Field
                key={k}
                label={cap(k)}
                value={String(c.offsets[k] || 0)}
                options={Array.from({ length: 11 }, (_, i) => [
                  String(i - 5),
                  i === 5
                    ? "Standard"
                    : i < 5
                      ? 5 - i + " easier"
                      : i - 5 + " harder",
                ])}
                onChange={(v) =>
                  update("offsets", { ...c.offsets, [k]: Number(v) })
                }
              />
            ))}
          </div>
        </section>
        <section className="card stack">
          <h2>Conversation</h2>
          <div className="grid2">
            {field("dialect", "Spanish variety", [
              ["es-MX", "Mexico"],
              ["es-PR", "Puerto Rico"],
              ["es-CO", "Colombia"],
              ["es-AR", "Argentina"],
              ["es-ES", "Spain"],
              ["es-CL", "Chile"],
              ["es-PE", "Peru"],
            ])}
            {field("corrections", "Corrections", [
              ["End", "At the end"],
              ["Immediate", "As we talk"],
              ["Off", "Off"],
            ])}
            {field("style", "Tutor personality")}
            {field("explanation", "Explanation language")}
            {field("interests", "Interests, separated by commas")}
            {field("avoid", "Topics to avoid")}
          </div>
          <label>
            Speaking speed · {c.speed}×
            <input
              type="range"
              min=".5"
              max="1.4"
              step=".05"
              value={c.speed}
              onChange={(e) => update("speed", +e.target.value)}
            />
          </label>
          <label className="row">
            <input
              type="checkbox"
              checked={c.memory}
              onChange={(e) => update("memory", e.target.checked)}
            />
            Enable tutor memory and suggestions
          </label>
          <small>
            Each AI task can use a different provider. Conversation includes
            recent turns and preferences. Corrections and memory extraction can
            send your latest message separately. Approved memories can inform
            conversations when memory is on. Manage them in My library.
            {!s.capabilities.memory &&
              " Tutor memory is disabled by the administrator."}
          </small>
        </section>
        <div className="row">
          <button
            onClick={() =>
              send("preferences", c, () => done("Preferences saved"))
            }
          >
            Save settings
          </button>
          <strong role="status">{saved}</strong>
        </div>
        <section className="card stack">
          <h2>Account</h2>
          <p>
            {s.usage} of {s.limit} provider requests used today
          </p>
          <details>
            <summary>AI features</summary>
            {Object.entries(s.capabilities).map(([k, enabled]) => (
              <div className="line" key={k}>
                <span>
                  {
                    (
                      {
                        conversation: "Conversation",
                        correction: "Grammar feedback",
                        exercise: "Exercise generation",
                        assessment: "Level tests",
                        memory: "Memory extraction",
                        speech: "Voice generation",
                        transcription: "Speech recognition",
                      } as Record<string, string>
                    )[k]
                  }
                </span>
                <strong>
                  {enabled
                    ? "Configured"
                    : k === "speech" || k === "transcription"
                      ? "Browser"
                      : "Off"}
                </strong>
              </div>
            ))}
            {s.admin && (
              <a href="/admin/study/taskroute/">Manage AI task routes</a>
            )}
          </details>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const f = e.currentTarget;
              send("password", Object.fromEntries(new FormData(f)), () => {
                f.reset();
                done("Password updated");
              });
            }}
            className="stack"
          >
            <div className="grid2">
              <label>
                Current password
                <input
                  name="current"
                  type="password"
                  autoComplete="current-password"
                  required
                />
              </label>
              <label>
                New password
                <input
                  name="password"
                  type="password"
                  autoComplete="new-password"
                  required
                />
              </label>
            </div>
            <button className="light">Change password</button>
          </form>
        </section>
      </div>
    </>
  );
}
