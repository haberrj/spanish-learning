import { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource-variable/dm-sans";
import "@fontsource-variable/fraunces";
import {
  Compass,
  BookMarked,
  ChartNoAxesCombined,
  MessageCircle,
  Settings,
  House,
  NotebookPen,
  ClipboardCheck,
  Shield,
  LogOut,
  ArrowRight,
  ChevronRight,
  Zap,
  Clock3,
  X,
  Sunrise,
  Check,
} from "lucide-react";
import {
  api,
  stopPlayback,
  bands,
  Studio,
  useStudio,
  Title,
  State,
  RecordData,
  label,
  icons,
  skills,
  cap,
  Meter,
  date,
} from "./core";
import { Practice, Tests, Exercise } from "./practice";
import { Tutor } from "./tutor";
import { Progress, Library, SettingsView } from "./profile";
import "./styles.css";
const routes: Record<string, [string, typeof House]> = {
  today: ["Today", House],
  practice: ["Practice", Compass],
  lessons: ["Lessons", BookMarked],
  tutor: ["Conversation", MessageCircle],
  tests: ["Level tests", ClipboardCheck],
  progress: ["Progress", ChartNoAxesCombined],
  library: ["My library", NotebookPen],
  settings: ["Settings", Settings],
};
function Brand() {
  return (
    <div className="brand">
      <Sunrise strokeWidth={2.2} size={38} />
      Rumbo
    </div>
  );
}
function Login({
  signIn,
  error,
  busy,
}: {
  signIn: (data: RecordData) => void;
  error: string;
  busy: boolean;
}) {
  return (
    <main className="login">
      <div className="poster">
        <Brand />
        <h1>
          Un día
          <br />a la vez.
        </h1>
        <p>One day at a time.</p>
      </div>
      <div className="access">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            signIn(Object.fromEntries(new FormData(e.currentTarget)));
          }}
        >
          <div className="eyebrow">Spanish studio</div>
          <h1>¡Bienvenido!</h1>
          <p>Sign in to your learning space.</p>
          <label>
            Username
            <input name="username" required autoComplete="username" />
          </label>
          <label>
            Password
            <input
              name="password"
              type="password"
              required
              autoComplete="current-password"
            />
          </label>
          {error && <p role="alert">{error}</p>}
          <button disabled={busy}>
            {busy ? "Signing in…" : "Sign in"}
            <ArrowRight size={18} />
          </button>
          <small>Need an account? Ask your studio admin for access.</small>
        </form>
      </div>
    </main>
  );
}
function Dashboard() {
  const { s, go, start, resume } = useStudio();
  const earned = s.series.find((v) => v.day === s.today)?.xp || 0;
  const next = s.mastery.find((x) => x.ready);
  const current = new Date(s.today + "T12:00");
  const week = Array.from({ length: 7 }, (_, i) => {
    const d = new Date(current);
    d.setDate(d.getDate() - ((d.getDay() + 6) % 7) + i);
    return d;
  });
  const rated = skills.filter((k) => s.scores[k] != null);
  const goal = s.prefs.daily;
  const newest = s.history[0];
  const plan = [...skills].sort(
    (a, b) => (s.scores[a] ?? 0) - (s.scores[b] ?? 0),
  );
  return (
    <>
      <Title
        tag={current.toLocaleDateString("en-GB", {
          weekday: "long",
          day: "numeric",
          month: "long",
        })}
        title={"¡Hola, " + s.name + "!"}
      >
        <span className="xp">
          <Zap size={17} fill="currentColor" />
          {s.xp.toLocaleString()} XP
        </span>
      </Title>
      <div className="dashboard">
        <div className="stack">
          <section className="hero">
            <div className="eyebrow">
              {s.resume
                ? "In progress"
                : next
                  ? "Ready for review"
                  : !s.count
                    ? "First steps"
                    : "Your next session"}
            </div>
            <h2>
              {s.resume
                ? "Finish your level test"
                : next
                  ? next.topic
                  : !s.count
                    ? "Find your starting point"
                    : "Let’s talk Spanish"}
            </h2>
            <p>
              {s.resume
                ? "Continue from question " + (s.resume.position + 1) + "."
                : next
                  ? "Revisit " + next.skill + " with a focused exercise."
                  : !s.count
                    ? "Take a short placement test to shape your daily practice."
                    : "Explore a new topic with your conversation partner."}
            </p>
            <button
              onClick={() =>
                s.resume
                  ? resume(s.resume)
                  : next
                    ? start({ skill: next.skill, topic: next.topic })
                    : !s.count
                      ? go("tests")
                      : go("tutor")
              }
            >
              {s.resume
                ? "Resume test"
                : next
                  ? "Review now"
                  : !s.count
                    ? "Explore tests"
                    : "Start talking"}{" "}
              <ArrowRight size={17} />
            </button>
          </section>
          <div>
            <div className="row spread">
              <h2>Practice by skill</h2>
              <button className="link" onClick={() => go("practice")}>
                View all <ChevronRight size={15} />
              </button>
            </div>
            <div className="grid2 skills">
              {skills.map((k, i) => {
                const Icon = icons[k];
                return (
                  <button
                    key={k}
                    className={"skill " + k}
                    onClick={() => start({ skill: k, open: true })}
                  >
                    <span className="badge">
                      <Icon />
                    </span>
                    <span>
                      {cap(k)}
                      <small>
                        {
                          [
                            "Read a short passage",
                            "Tune in to Spanish",
                            "Put it in words",
                            "Practice aloud",
                          ][i]
                        }
                      </small>
                    </span>
                    <ChevronRight size={17} />
                  </button>
                );
              })}
            </div>
          </div>
          <div className="card">
            <div className="row spread">
              <h3>Today's plan</h3>
              <small>Goal · {bands[s.prefs.target]}</small>
            </div>
            <p>Start with your least practiced or lowest rated skills.</p>
            {plan.map((k) => {
              const review = s.mastery.find((m) => m.skill === k && m.ready);
              const done = s.practiced.includes(k);
              return (
                <div key={k} className="line">
                  <div>
                    <strong>{cap(k)}</strong>
                    <small>
                      {review
                        ? "Review " + review.topic
                        : s.scores[k] == null
                          ? "Establish your baseline"
                          : label(s.scores[k])}
                    </small>
                  </div>
                  {done ? (
                    <span className="row">
                      <Check size={16} />
                      Done
                    </span>
                  ) : (
                    <button
                      className="light"
                      onClick={() =>
                        start({
                          skill: k,
                          topic: review?.topic || "",
                          open: s.capabilities.correction && !review,
                        })
                      }
                    >
                      {review ? "Review" : "Practice"}
                      <ChevronRight size={14} />
                    </button>
                  )}
                </div>
              );
            })}
          </div>
          <div className="card">
            <div className="row spread">
              <h3>{newest ? "Last activity" : "Your first conversation"}</h3>
              {newest && <small>{date(newest.created)}</small>}
            </div>
            <p>
              {newest
                ? cap(newest.skill) + " · " + newest.topic
                : "Choose a topic or let your tutor start the conversation."}
            </p>
            <button
              className="link"
              onClick={() => go(newest ? "progress" : "tutor")}
            >
              {newest ? "See your progress" : "Meet your tutor"}{" "}
              <ArrowRight size={16} />
            </button>
          </div>
        </div>
        <div className="stack side">
          <section className="card">
            <div className="row spread">
              <h3>Daily goal</h3>
              <button
                className="link"
                aria-label="Change goal"
                onClick={() => go("settings")}
              >
                <Settings size={17} />
              </button>
            </div>
            <div className="row goal">
              <div
                className="ring"
                style={{
                  background:
                    "conic-gradient(var(--orange) " +
                    Math.min(100, (earned / goal) * 100) +
                    "%, #f5e9d8 0)",
                }}
              >
                <div>
                  <Zap fill="currentColor" />
                </div>
              </div>
              <div>
                <b>
                  {earned} <i>/ {goal} XP</i>
                </b>
                <small>
                  {earned >= goal
                    ? "Goal reached!"
                    : goal - earned + " XP to go today"}
                </small>
              </div>
            </div>
            <div className="week">
              {week.map((d) => {
                const key = [
                  d.getFullYear(),
                  String(d.getMonth() + 1).padStart(2, "0"),
                  String(d.getDate()).padStart(2, "0"),
                ].join("-");
                const value = s.series.find((x) => x.day === key)?.xp || 0;
                return (
                  <div key={key} className={key === s.today ? "today" : ""}>
                    <small>
                      {d.toLocaleDateString("en-US", { weekday: "narrow" })}
                    </small>
                    <div
                      className={value >= goal ? "done" : value ? "active" : ""}
                      title={value + " XP"}
                    >
                      {value >= goal ? <Check size={15} /> : d.getDate()}
                    </div>
                  </div>
                );
              })}
            </div>
          </section>
          <section className="card">
            <h3>Spanish level</h3>
            <div className="level">
              {s.level === null ? "Getting started" : label(s.level)}
            </div>
            <small>
              {rated.length === 4
                ? "Unofficial CEFR estimate"
                : rated.length + " of 4 skills estimated"}
            </small>
            {skills.map((k) => (
              <div key={k} className="track">
                <div className="row spread">
                  {cap(k)}
                  <strong>{label(s.scores[k])}</strong>
                </div>
                <Meter value={(s.scores[k] || 0) / 6.9} />
              </div>
            ))}
            <button className="light full" onClick={() => go("tests")}>
              <ClipboardCheck size={17} />
              Take a level test
            </button>
          </section>
        </div>
      </div>
    </>
  );
}
function App() {
  const [s, setState] = useState<State>(),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [run, setRun] = useState<RecordData | null>(null);
  const [page, setPage] = useState(
    Object.hasOwn(routes, location.hash.slice(1))
      ? location.hash.slice(1)
      : "today",
  );
  const pending = useRef(false);
  function navigate(p: string) {
    stopPlayback();
    setRun(null);
    setPage(p);
    setError("");
    window.scrollTo(0, 0);
  }
  function go(p: string) {
    if (!pending.current) {
      navigate(p);
      history.pushState(null, "", "#" + p);
    }
  }
  async function send(
    op: string,
    data: RecordData,
    done?: (result: any) => void,
  ) {
    if (pending.current) return;
    pending.current = true;
    setBusy(true);
    setError("");
    try {
      const r = await api(op, data);
      done?.(r);
      setState(await api("state"));
    } catch (e) {
      setError((e as Error).message);
      if (op !== "login")
        api("state")
          .then((next) => {
            if (!next.name) setState(next);
          })
          .catch(() => {});
    } finally {
      pending.current = false;
      setBusy(false);
    }
  }
  useEffect(() => {
    api("state")
      .then(setState)
      .catch(() => setError("Cannot reach the studio. Please reload."));
    const back = () =>
      navigate(
        Object.hasOwn(routes, location.hash.slice(1))
          ? location.hash.slice(1)
          : "today",
      );
    window.addEventListener("popstate", back);
    return () => window.removeEventListener("popstate", back);
  }, []);
  function resume(r: RecordData) {
    setRun(r);
    window.scrollTo(0, 0);
  }
  function start(params: RecordData) {
    send("start", params, resume);
  }
  if (!s) return <main className="access">{error || "Opening Rumbo…"}</main>;
  if (!s.name)
    return (
      <Login error={error} busy={busy} signIn={(data) => send("login", data)} />
    );
  return (
    <Studio.Provider value={{ s, go, start, resume, send, busy }}>
      <aside>
        <Brand />
        <nav>
          {Object.entries(routes).map(([k, [name, Icon]]) => (
            <button
              key={k}
              className={page === k ? "selected" : ""}
              onClick={() => go(k)}
            >
              <Icon size={20} />
              {name}
            </button>
          ))}
        </nav>
        <div className="account">
          {s.admin && (
            <a href="/admin/">
              <Shield size={16} />
              Admin
            </a>
          )}
          <div className="row">
            <span className="initial">{s.name[0].toUpperCase()}</span>
            <strong>{s.name}</strong>
            <button
              className="link"
              aria-label="Sign out"
              onClick={() => send("logout", {}, () => navigate("today"))}
            >
              <LogOut size={18} />
            </button>
          </div>
        </div>
      </aside>
      <main className="workspace">
        <div className="canvas">
          {error && (
            <div className="warning" role="alert">
              {error}
              <button
                className="link"
                aria-label="Dismiss"
                onClick={() => setError("")}
              >
                <X />
              </button>
            </div>
          )}
          {busy && (
            <div className="working" role="status">
              <Clock3 size={15} />
              Working…
            </div>
          )}
          {run ? (
            <Exercise key={run.id} initial={run} />
          ) : page === "today" ? (
            <Dashboard />
          ) : page === "tests" ? (
            <Tests />
          ) : page === "practice" || page === "lessons" ? (
            <Practice key={page} lessons={page === "lessons"} />
          ) : page === "tutor" ? (
            <Tutor />
          ) : page === "progress" ? (
            <Progress />
          ) : page === "library" ? (
            <Library />
          ) : (
            <SettingsView />
          )}
        </div>
      </main>
    </Studio.Provider>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
