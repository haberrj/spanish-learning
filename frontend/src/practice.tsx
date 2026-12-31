import { useState } from "react";
import {
  Check,
  ChevronRight,
  Bookmark,
  ArrowLeft,
  RefreshCw,
} from "lucide-react";
import {
  Title,
  stopPlayback,
  RecordData,
  skills,
  icons,
  useStudio,
  cap,
  label,
  Field,
  bands,
  Meter,
  Audio,
  RecordVoice,
  Next,
} from "./core";
export function Practice({ lessons }: { lessons: boolean }) {
  const { s, start, go } = useStudio();
  const [band, setBand] = useState(s.prefs.starting),
    [rank, setRank] = useState("500"),
    [direction, setDirection] = useState("en-es"),
    [prompt, setPrompt] = useState("");
  const [open, setOpen] = useState(s.capabilities.correction);
  const [focus, focusOn] = useState(""),
    [skill, setSkill] = useState("reading");
  if (lessons)
    return (
      <>
        <Title tag="Build a foundation" title="Lessons">
          <Field
            label="Level"
            options={bands}
            value={bands[band]}
            onChange={(v) => setBand(bands.indexOf(v))}
          />
        </Title>
        <div className="grid2">
          {s.topics
            .filter((t) => t.level === band)
            .map((t) => (
              <section className="card stack" key={t.topic}>
                <div className="row spread">
                  <h2>{t.topic}</h2>
                  <Audio text={t.passage} compact />
                </div>
                <div className="passage" lang={s.language} dir={s.pack.dir}>
                  {t.passage}
                </div>
                <small>
                  {t.sublevel} ·{" "}
                  {t.complete
                    ? "Completed"
                    : t.ready
                      ? "Ready"
                      : "Suggested first · " + t.prerequisite}
                </small>
                <strong>{t.objective}</strong>
                <p>{t.tip}</p>
                <small>{t.reference}</small>
                <div className="row">
                  {skills.map((k) => (
                    <button
                      key={k}
                      className="light"
                      onClick={() => start({ skill: k, topic: t.topic })}
                    >
                      {cap(k)}
                    </button>
                  ))}
                </div>
              </section>
            ))}
        </div>
      </>
    );
  return (
    <>
      <Title tag="At your pace" title="Practice">
        <button className="light" onClick={() => go("settings")}>
          Adjust difficulty
        </button>
      </Title>
      <div className="stack">
        {s.capabilities.correction && (
          <label className="row">
            <input
              type="checkbox"
              checked={open}
              onChange={(e) => setOpen(e.target.checked)}
            />
            Open-ended writing and speaking with AI feedback
          </label>
        )}
        <div className="grid2 skills">
          {skills.map((k, i) => {
            const Icon = icons[k];
            return (
              <button
                key={k}
                className={"skill " + k}
                onClick={() => start({ skill: k, open })}
              >
                <span className="badge">
                  <Icon />
                </span>
                <span>
                  {cap(k)}
                  <small>
                    {
                      [
                        "Read and interpret",
                        "Listen for meaning",
                        open ? "Respond to a prompt" : "Complete the sentence",
                        open ? "Answer aloud" : "Say the missing word",
                      ][i]
                    }
                  </small>
                </span>
                <ChevronRight size={17} />
              </button>
            );
          })}
        </div>
        <div className="grid2">
          <section className="card stack">
            <h2>Vocabulary</h2>
            <Field
              label="Direction"
              value={direction}
              options={[
                ["en-es", "English → " + s.pack.name],
                ["es-en", s.pack.name + " → English"],
              ]}
              onChange={setDirection}
            />
            {s.language === "es" && (
              <Field
                label="Word list"
                value={rank}
                options={["100", "250", "500", "1017"].map((n) => [
                  n,
                  "First " + n + " entries",
                ])}
                onChange={setRank}
              />
            )}
            <button
              onClick={() =>
                start({ skill: "vocabulary", direction, rank: Number(rank) })
              }
            >
              Start review <Next />
            </button>
          </section>
          <section className="card stack">
            <h2>Writing journal</h2>
            <label>
              Custom prompt or homework
              <textarea
                maxLength={400}
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
                placeholder="Write about your day…"
              />
            </label>
            <small>
              {s.capabilities.correction
                ? "Receive AI feedback on your entry."
                : "Keep a personal writing history. AI feedback is off."}
            </small>
            <button onClick={() => start({ skill: "journal", prompt })}>
              Write an entry <Next />
            </button>
          </section>
        </div>
        {s.capabilities.exercise && (
          <section className="card stack">
            <h2>Personalized exercise</h2>
            <div className="grid2">
              <Field
                label="Skill"
                options={skills.map((k) => [k, cap(k)])}
                value={skill}
                onChange={setSkill}
              />
              <label>
                What would you like to practice?
                <input
                  value={focus}
                  maxLength={100}
                  onChange={(e) => focusOn(e.target.value)}
                  placeholder="e.g. Por and para at a market"
                />
              </label>
            </div>
            <small>
              {s.capabilities.correction ||
              skill === "reading" ||
              skill === "listening"
                ? "AI practice builds mastery and XP. Level tests use the curated question bank."
                : "You can generate a prompt and save your response. AI corrections are off."}
            </small>
            <button
              onClick={() => start({ skill, topic: focus, generate: true })}
            >
              Create exercise <Next />
            </button>
          </section>
        )}
        <Review />
      </div>
    </>
  );
}
export function Review() {
  const { s, start } = useStudio();
  return (
    <section className="card">
      <h2>Focus areas</h2>
      <p>Topics with the most room to grow come first.</p>
      {s.mastery.length ? (
        s.mastery.slice(0, 8).map((m) => {
          const match =
            s.topics.some((x) => x.topic === m.topic) ||
            m.skill === "vocabulary";
          return (
            <div key={m.skill + m.topic} className="line">
              <div>
                <strong>{m.topic}</strong>
                <small>
                  {cap(m.skill)} · {m.count} attempts ·{" "}
                  {Math.round(m.strength * 100)}% mastery
                </small>
              </div>
              <button
                className={m.ready ? "" : "light"}
                onClick={() =>
                  start(
                    match || s.capabilities.exercise
                      ? { skill: m.skill, topic: m.topic }
                      : {
                          skill: "journal",
                          prompt:
                            "Write a short paragraph practicing " + m.topic,
                        },
                  )
                }
              >
                {m.ready ? "Review now" : "Practice"} <RefreshCw size={14} />
              </button>
            </div>
          );
        })
      ) : (
        <small>Complete an unassisted exercise to begin.</small>
      )}
    </section>
  );
}
const tests = [
  [
    "placement",
    "Placement test",
    "Find a starting level across all four skills.",
    12,
  ],
  ["quick", "Quick check", "Sample each skill for a small adjustment.", 4],
  [
    "full",
    "Full assessment",
    "Reassess all four skills, with room for a level jump.",
    20,
  ],
  [
    "challenge",
    "Level challenge",
    "Start a band higher and demonstrate your readiness.",
    12,
  ],
  ["skill", "Single skill", "Focus on just one area.", 6],
] as const;
export function Tests() {
  const { s, start, resume, send } = useStudio();
  const [skill, setSkill] = useState("reading");
  return (
    <>
      <Title title="Level tests" tag={"Your " + s.pack.name + ", today"} />
      <div className="stack">
        {s.resume && (
          <div className="card row spread">
            <strong>
              {cap(s.resume.mode)} · {s.resume.position} of {s.resume.total}{" "}
              done
            </strong>
            <div className="row">
              <button onClick={() => resume(s.resume)}>Resume test</button>
              <button
                className="light"
                onClick={() => send("cancel", { id: s.resume.id })}
              >
                Discard
              </button>
            </div>
          </div>
        )}
        <div className="notice">
          These are unofficial CEFR estimates.{" "}
          {s.capabilities.assessment
            ? "A model reviews written and spoken responses."
            : "Guided mode checks specific words and comprehension. Connect AI for open-ended assessment."}{" "}
          Speaking requires a microphone and checks your transcript, not your
          accent.{" "}
          {s.resume && "Starting another test replaces your unfinished test."}
        </div>
        <div className="grid2">
          {tests.map(([mode, title, desc, n]) => (
            <section key={mode} className="card stack">
              <div className="eyebrow">{n} questions</div>
              <h2>{title}</h2>
              <p>{desc}</p>
              {mode === "skill" && (
                <Field
                  value={skill}
                  label="Choose skill"
                  options={skills.map((k) => [k, cap(k)])}
                  onChange={setSkill}
                />
              )}
              <button
                onClick={() => {
                  if (!s.resume || confirm("Replace the unfinished test?"))
                    start({ mode, skill });
                }}
              >
                Start {title.toLowerCase()} <Next />
              </button>
            </section>
          ))}
        </div>
      </div>
    </>
  );
}
export function Exercise({ initial }: { initial: RecordData }) {
  const { s, send, go, start, busy } = useStudio();
  const [run, setRun] = useState(initial),
    [answer, set] = useState(""),
    [fb, show] = useState<RecordData>(),
    [help, hint] = useState(false),
    [voice, recorded] = useState(false),
    [rating, rate] = useState(""),
    [saved, save] = useState(false);
  const test = run.mode !== "practice";
  const q = run.current;
  function submit() {
    send(
      "submit",
      { id: run.id, position: run.position, answer, assisted: help, voice },
      (r) => {
        if (test) {
          setRun(r.run);
          reset();
        } else show(r.feedback);
        stopPlayback();
        window.scrollTo(0, 0);
      },
    );
  }
  function reset() {
    set("");
    show(undefined);
    hint(false);
    recorded(false);
    rate("");
    save(false);
  }
  if (test && run.finished)
    return (
      <>
        <Title
          tag="Test complete · +50 bonus XP"
          title={
            run.result.level == null ? "Skill update" : label(run.result.level)
          }
        />
        <section className="card stack">
          <h2>Your results</h2>
          <p>
            {run.result.kind} · Unofficial estimate
            {run.result.previous != null
              ? " · Previously " + label(run.result.previous)
              : ""}
          </p>
          {Object.entries(run.result.scores as Record<string, number>).map(
            ([k, v]) => (
              <div key={k}>
                <div className="row spread">
                  {cap(k)}
                  <strong>{label(v)}</strong>
                </div>
                <Meter value={v / 6.9} />
              </div>
            ),
          )}
          <button onClick={() => go("progress")}>
            Review answers <Next />
          </button>
        </section>
      </>
    );
  const spoken = q.skill === "speaking",
    audio = q.skill === "listening";
  return (
    <div className="narrow stack">
      <button className="link" onClick={() => go(test ? "tests" : "practice")}>
        <ArrowLeft size={16} />
        {test ? "Pause test" : "All practice"}
      </button>
      <div className="row spread">
        <span className="eyebrow">
          {test
            ? cap(run.mode) + " · " + (run.position + 1) + " / " + run.total
            : (q.generated ? "AI practice · " : "") + q.topic}
        </span>
        <b>
          {cap(q.skill)}
          {q.skill !== "vocabulary" && " · " + bands[q.level]}
        </b>
      </div>
      {test && <Meter value={run.position / run.total} />}
      <section className="card stack question">
        {q.passage && (!audio || help) && (
          <div className="passage" lang={s.language} dir={s.pack.dir}>
            {q.passage}
          </div>
        )}
        {audio && (
          <div className="row">
            <Audio text={q.passage} />
            {!test && !help && !fb && (
              <button className="link" onClick={() => hint(true)}>
                Reveal transcript (assisted)
              </button>
            )}
          </div>
        )}
        {q.skill === "vocabulary" && (
          <small>
            Translate into {q.direction === "es-en" ? "English" : s.pack.name}.
            Include written accents.
          </small>
        )}
        <h2 dir="auto">{q.prompt}</h2>
        {q.references?.length > 0 && (
          <small>Grammar references · {q.references.join(", ")}</small>
        )}
        {q.choices ? (
          q.choices.map((choice: string) => (
            <button
              key={choice}
              disabled={!!fb}
              onClick={() => set(choice)}
              className={"option " + (choice === answer ? "chosen" : "")}
            >
              {choice}
              {choice === answer && <Check size={17} />}
            </button>
          ))
        ) : (
          <>
            {!q.open && q.skill !== "vocabulary" && (
              <small>{spoken ? "Say" : "Enter"} only the missing word.</small>
            )}
            {spoken && !fb && (
              <>
                <RecordVoice
                  onText={(t) => {
                    set(t);
                    recorded(true);
                  }}
                />
                <small>
                  {s.transcribe
                    ? "Recording goes to the configured transcription provider."
                    : "Browser speech recognition may use an external service."}{" "}
                  {test
                    ? "Re-record if the transcript is wrong."
                    : "Typing counts as assisted."}
                </small>
              </>
            )}
            {q.open ? (
              <textarea
                rows={6}
                placeholder="En español…"
                aria-label="Your response"
                value={answer}
                readOnly={!!fb || (test && spoken)}
                maxLength={3000}
                onChange={(e) => {
                  set(e.target.value);
                  recorded(false);
                }}
              />
            ) : (
              <input
                aria-label="Your response"
                placeholder="Tu respuesta…"
                autoComplete="off"
                value={answer}
                readOnly={!!fb || (test && spoken)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && answer.trim() && !fb) submit();
                }}
                onChange={(e) => {
                  set(e.target.value);
                  recorded(false);
                }}
              />
            )}
          </>
        )}
        {!fb && (
          <button disabled={busy || !answer.trim()} onClick={submit}>
            {test ? "Submit and continue" : "Check answer"}
            <Next />
          </button>
        )}
      </section>
      {fb && (
        <section className="card stack">
          <div className="row spread">
            <h2>
              {fb.score === null
                ? "Saved"
                : fb.score === 1
                  ? "¡Muy bien!"
                  : fb.score >= 0.5
                    ? "Good progress"
                    : "Let’s review"}
            </h2>
            <strong>+{fb.xp} XP</strong>
          </div>
          {fb.correction && <b>{fb.correction}</b>}
          <p>{fb.explanation}</p>
          {fb.retry && <p>{fb.retry}</p>}
          {fb.assisted && <small>Assisted practice · level unchanged</small>}
          {skills.includes(q.skill) && (
            <>
              <small>
                {rating
                  ? "Feedback saved for " + q.skill
                  : "How was the difficulty? · Optional"}
              </small>
              <div className="row">
                {["easy", "right", "hard"].map((key, i) => (
                  <button
                    className={rating === key ? "" : "light"}
                    disabled={!!rating}
                    key={key}
                    onClick={() =>
                      send("rate", { id: fb.id, rating: key }, () => rate(key))
                    }
                  >
                    {["Too easy", "Just right", "Too hard"][i]}
                  </button>
                ))}
              </div>
            </>
          )}
          <div className="row">
            <button
              onClick={() =>
                start({
                  skill: q.journal ? "journal" : q.skill,
                  open: q.open,
                  direction: q.direction,
                  rank: q.rank,
                  generate: q.generated,
                  topic: q.generated ? q.topic : undefined,
                })
              }
            >
              Next exercise <Next />
            </button>
            <button
              className="light"
              disabled={saved}
              onClick={() =>
                send(
                  "note",
                  {
                    text: (
                      q.prompt +
                      " — " +
                      (fb.correction || answer) +
                      " · " +
                      fb.explanation
                    ).slice(0, 600),
                  },
                  () => save(true),
                )
              }
            >
              <Bookmark size={16} />
              {saved ? "Saved" : "Save to library"}
            </button>
          </div>
        </section>
      )}
    </div>
  );
}
