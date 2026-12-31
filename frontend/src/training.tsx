import { useState } from "react";
import {
  Audio,
  Field,
  Title,
  useStudio,
  cap,
  playSpeech,
  RecordVoice,
  skills,
} from "./core";
import {
  type Act,
  download,
  Form,
  Input,
  Row,
  SelectTabs,
  useArea,
  translate as t,
} from "./shared";

export function Daily() {
  const { s, start, go } = useStudio();
  const earned = s.series.find((day) => day.day === s.today)?.xp || 0;
  const remaining = Math.max(0, s.prefs.daily - earned);
  const suggestedMinutes =
    5 * Math.max(1, Math.min(4, Math.ceil(remaining / 15)));
  const [time, set] = useState(String(suggestedMinutes)),
    [focus, choose] = useState("Auto");
  const due = s.mastery.filter((m) => m.ready);
  const priority = (skill: string) => {
    const current = s.scores[skill];
    if (current == null) return -1;
    return (
      current +
      (current >= s.prefs.target ? 2 : 0) +
      (s.practiced.includes(skill) ? 0.4 : 0)
    );
  };
  const ranked = [...skills].sort((a, b) => priority(a) - priority(b));
  const plan = [
    ...due.map((r) => ({
      skill: r.skill,
      topic: r.topic,
      reason: "Due · " + Math.round(r.strength * 100) + "% mastery",
    })),
    ...ranked.map((k) => ({
      skill: k,
      topic: "",
      reason: s.practiced.includes(k)
        ? "Extra practice"
        : s.scores[k] == null
          ? "Build a baseline"
          : s.scores[k] >= s.prefs.target
            ? "Maintain your target level"
            : "Work toward your target",
    })),
  ];
  const picks = (
    focus === "Auto" ? plan : plan.filter((r) => r.skill === focus)
  ).slice(0, +time / 5);
  const week = s.series.filter(
    (x) => Date.parse(s.today) - Date.parse(x.day) < 7 * 86400000,
  );
  let count = 0;
  const days = new Set(s.series.filter((v) => v.xp > 0).map((v) => v.day));
  let now = Date.parse(s.today) - (days.has(s.today) ? 0 : 86400000);
  while (days.has(new Date(now).toISOString().slice(0, 10))) {
    count++;
    now -= 86400000;
  }
  return (
    <div className="card">
      <h3>{t("Today's plan")}</h3>
      <p>
        {s.prefs.goal} · {due.length} due for review
      </p>
      <small>
        {remaining
          ? remaining +
            " XP to your goal. We estimate five minutes per activity."
          : "Daily goal reached. Further practice is optional."}
      </small>
      <div className="grid2">
        <Field
          label="Minutes available"
          value={time}
          onChange={set}
          options={["5", "10", "15", "20"]}
        />
        <Field
          label="Focus"
          value={focus}
          options={["Auto", ...skills]}
          onChange={choose}
        />
      </div>
      {picks.map((v, i) => (
        <div className="line" key={i}>
          <div>
            <strong>
              {cap(v.skill)} {v.topic}
            </strong>
            <small>{v.reason}</small>
          </div>
          <button
            className="light"
            onClick={() => start({ skill: v.skill, topic: v.topic })}
          >
            Start
          </button>
        </div>
      ))}
      <small>
        Last seven days · {week.length} study days ·{" "}
        {week.reduce((n, x) => n + x.xp, 0)} XP
      </small>
      {s.account.options.streaks && (
        <p>
          {count} consecutive days · {Math.floor(s.xp / 100)} hundred-XP
          milestones reached
        </p>
      )}
      <button className="link" onClick={() => go("trainers")}>
        Open trainers and personal decks
      </button>
    </div>
  );
}
type Phrase = [string, string, string, string];
function Phrases({
  topics,
  act,
  waiting,
}: {
  topics: Record<string, Phrase[]>;
  act: Act;
  waiting: boolean;
}) {
  const [topic, select] = useState(Object.keys(topics)[0]);
  const [index, setIndex] = useState(0);
  const [show, reveal] = useState(false);
  const rows = topics[topic];
  const [term, sense, example, translation] = rows[index];
  function move(i: number) {
    setIndex(i);
    reveal(false);
  }
  return (
    <section className="card stack">
      <h2>Everyday Spanish</h2>
      <Field
        label="Situation"
        value={topic}
        options={Object.keys(topics)}
        onChange={(v) => {
          select(v);
          move(0);
        }}
      />
      <div aria-live="polite" aria-atomic="true" className="stack">
        <small>
          {index + 1} of {rows.length}
        </small>
        <h3 lang="es">{term}</h3>
        <p lang="es">{example}</p>
        {show && (
          <div lang="en">
            <b>{sense}</b>
            <p>{translation}</p>
          </div>
        )}
      </div>
      <div className="row">
        <Audio key={example} text={example} />
        <button aria-expanded={show} onClick={() => reveal(!show)}>
          {show ? "Hide meaning" : "Show meaning"}
        </button>
        <button
          className="light"
          onClick={() => move((index + 1) % rows.length)}
        >
          Next phrase
        </button>
      </div>
      <div className="row">
        <button
          className="light"
          disabled={waiting}
          onClick={() =>
            act("import", { deck: topic, tsv: example + "\t" + translation })
          }
        >
          Save phrase
        </button>
        <button
          className="light"
          disabled={waiting}
          onClick={() =>
            act("import", {
              deck: topic,
              tsv: rows.map(([, , es, en]) => es + "\t" + en).join("\n"),
            })
          }
        >
          Save all {rows.length}
        </button>
      </div>
      <small>Saved sentences appear in Cards under “{topic}”.</small>
    </section>
  );
}

function Verbs({ verbs }: { verbs: Row }) {
  const { s } = useStudio();
  const [verb, set] = useState("hablar"),
    [tense, change] = useState("Present"),
    [person, next] = useState(0),
    [result, show] = useState("");
  const tenses = [
    "Present",
    "Preterite",
    "Imperfect",
    "Future",
    "Conditional",
  ].slice(0, verbs[verb].length);
  const forms = verbs[verb][tenses.indexOf(tense)].split(" ");
  const people = [
    "yo",
    "tú",
    "él / ella / usted",
    "nosotros",
    "vosotros",
    "ellos / ustedes",
  ];
  // Keep the entire reference table, but practise the plural address used locally.
  const persons =
    s.prefs.dialect === "es-ES" ? [0, 1, 2, 3, 4, 5] : [0, 1, 2, 3, 5];
  return (
    <section className="card stack">
      <h2>Conjugation</h2>
      <div className="grid2">
        <Field
          label="Verb"
          options={Object.keys(verbs)}
          value={verb}
          onChange={(v) => {
            set(v);
            show("");
          }}
        />
        <Field
          label="Tense"
          options={tenses}
          value={tense}
          onChange={(v) => {
            change(v);
            show("");
          }}
        />
      </div>
      <Form
        key={person + verb + tense}
        label="Check form"
        submit={(d) =>
          show(
            d.answer.toLowerCase().trim().normalize() === forms[person]
              ? "Correct"
              : "Try again · " + forms[person],
          )
        }
      >
        <Input name="answer" label={people[person] + " · " + verb} />
      </Form>
      <div role="status">{result}</div>
      <button
        className="light"
        onClick={() => {
          next(persons[(persons.indexOf(person) + 1) % persons.length]);
          show("");
        }}
      >
        Next person
      </button>
      <details>
        <summary>Full paradigm</summary>
        {people.map((p, i) => (
          <div key={p} className="line">
            {p}
            <b>{forms[i]}</b>
          </div>
        ))}
      </details>
    </section>
  );
}
function Culture() {
  const { s } = useStudio();
  const [speed, change] = useState(String(s.prefs.speed)),
    [msg, show] = useState(""),
    [speech, result] = useState("");
  const [dialect, title, line, question, correct, a, b, note] =
    s.pack.culture.find((r: string[]) => r[0] === s.prefs.dialect) ||
    s.pack.culture[0];
  return (
    <section className="card stack">
      <div className="eyebrow">{dialect} · Original dialogue</div>
      <h2>{title}</h2>
      <label>
        Listening speed · {speed}×
        <input
          type="range"
          min=".5"
          max="1.4"
          step=".05"
          value={speed}
          onChange={(e) => change(e.target.value)}
        />
      </label>
      <button
        onClick={() =>
          playSpeech(line, s, +speed).catch((e) => show(e.message))
        }
      >
        Play recording
      </button>
      <strong>{question}</strong>
      <div className="row">
        {[a, correct, b].sort().map((v) => (
          <button
            key={v}
            className="light"
            onClick={() =>
              show(v === correct ? "Correct · " + note : "Try listening again")
            }
          >
            {v}
          </button>
        ))}
      </div>
      <p role="status">{msg}</p>
      <details>
        <summary>Transcript and usage</summary>
        <p dir="auto">{line}</p>
        {note}
      </details>
      <p>{s.pack.sounds}</p>
      {s.services.pronunciation.includes(dialect) ? (
        <>
          <small>
            Read the transcript aloud. Scores are uncertain and may reflect
            accent or noise. Audio goes to a speech provider and is discarded
            here.
          </small>
          <RecordVoice reference={line} onText={result} />
          <p role="status">{speech}</p>
        </>
      ) : (
        <small>Audio assessment is unavailable for this variety.</small>
      )}
    </section>
  );
}
export function Trainers() {
  const { s } = useStudio();
  const { data, act, notice, waiting } = useArea("training");
  const tabs = [
    "Cards",
    "Listening",
    ...(s.language === "es" ? ["Verbs", "Phrases"] : []),
  ];
  const [tab, set] = useState(tabs[0]),
    [deck, select] = useState("All"),
    [back, flip] = useState(false);
  const cards: Row[] = data.cards || [],
    rows = cards.filter((c) => deck === "All" || deck === c.deck),
    c = rows[0];
  return (
    <div className="stack">
      <Title title="Trainers" tag={s.pack.name} />
      <SelectTabs tabs={tabs} active={tab} set={set} />
      {notice}
      {tab === "Cards" ? (
        <div className="grid2">
          <section className="card stack">
            <h2>Personal review</h2>
            <Field
              label="Deck"
              options={["All", ...new Set<string>(cards.map((c) => c.deck))]}
              value={deck}
              onChange={(v) => {
                select(v);
                flip(false);
              }}
            />
            {c ? (
              <>
                <small>
                  {rows.filter((x) => Date.parse(x.due) <= Date.now()).length}{" "}
                  due · next {new Date(c.due).toLocaleString()}
                </small>
                <h2 dir="auto">{c.front}</h2>
                {back ? (
                  <>
                    <p dir="auto">{c.back}</p>
                    <div className="row">
                      {["Again", "Hard", "Good", "Easy"].map((x, grade) => (
                        <button
                          className="light"
                          key={x}
                          onClick={() =>
                            act(
                              "sync",
                              {
                                events: [
                                  {
                                    id: c.id,
                                    version: c.version,
                                    grade,
                                    token: crypto.randomUUID(),
                                  },
                                ],
                              },
                              () => flip(false),
                            )
                          }
                        >
                          {x}
                        </button>
                      ))}
                    </div>
                  </>
                ) : (
                  <button onClick={() => flip(true)}>Reveal</button>
                )}
                <button
                  className="link"
                  onClick={() =>
                    confirm("Remove this card?") &&
                    act("remove-card", { id: c.id }, () => flip(false))
                  }
                >
                  Remove card
                </button>
                <button
                  className="light"
                  onClick={() =>
                    download(
                      "rumbo-anki.tsv",
                      "#separator:tab\n#html:false\n" +
                        rows.map((x) => x.front + "\t" + x.back).join("\n"),
                    )
                  }
                >
                  Export Anki TSV
                </button>
              </>
            ) : (
              <p>Add a card or import a plain-text Anki deck to get started.</p>
            )}
            <a href="/static/offline.html">
              Download lessons and review offline
            </a>
          </section>
          <section className="card stack">
            <h2>Build a deck</h2>
            <Form
              label="Add cards"
              submit={(v) =>
                act("import", v, () => {
                  select(v.deck);
                  flip(false);
                })
              }
            >
              <Input name="deck" label="Collection" value="My phrases" />
              <label>
                Plain text · front and back separated by a tab
                <textarea
                  name="tsv"
                  required
                  placeholder={"Buenos días\tGood morning"}
                />
              </label>
              <label>
                Import Anki text export
                <input
                  type="file"
                  accept=".tsv,.txt"
                  onChange={async (e) => {
                    const el = e.currentTarget,
                      file = el.files?.[0];
                    if (file && file.size < 200000)
                      (
                        el.form!.elements.namedItem(
                          "tsv",
                        ) as HTMLTextAreaElement
                      ).value = await file.text();
                  }}
                />
              </label>
            </Form>
            <Form
              label="Add one phrase"
              submit={(v) =>
                act("import", { deck: v.name, tsv: v.front + "\t" + v.back })
              }
            >
              <Input name="name" label="Deck name" value="My phrases" />
              <Input name="front" label="Front" />
              <Input name="back" label="Back" />
            </Form>
          </section>
        </div>
      ) : tab === "Listening" ? (
        <Culture />
      ) : tab === "Phrases" ? (
        data.phrases &&
        Object.keys(data.phrases).length > 0 && (
          <Phrases topics={data.phrases} act={act} waiting={waiting} />
        )
      ) : (
        data.verbs && <Verbs verbs={data.verbs} />
      )}
    </div>
  );
}
