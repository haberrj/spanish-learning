import { useEffect, useRef, useState } from "react";
import { Trash2, ArrowLeft, Send, Volume2, VolumeX } from "lucide-react";
import {
  useStudio,
  Title,
  Field,
  Audio,
  RecordVoice,
  RecordData,
  Next,
  bands,
  date,
  playSpeech,
  stopPlayback,
} from "./core";
export function Tutor() {
  const { s, send, busy, go } = useStudio();
  const [chat, setChat] = useState<RecordData>(),
    [mode, setMode] = useState("Natural"),
    [topic, setTopic] = useState(""),
    [story, setStory] = useState(String(s.news[0]?.id || "")),
    [temporary, temp] = useState(false);
  const [text, set] = useState(""),
    [voice, record] = useState(false),
    [autoplay, play] = useState(false),
    [summary, end] = useState(false);
  const [caption, showCaption] = useState(""),
    [live, setLive] = useState(false),
    [micKey, resetMic] = useState(0),
    [openVoice, showVoice] = useState(false);
  const active = useRef<AbortController | null>(null);
  function interrupt() {
    active.current?.abort();
    active.current = null;
    stopPlayback();
    setLive(false);
    resetMic((key) => key + 1);
    showCaption("");
  }
  useEffect(
    () => () => {
      active.current?.abort();
      stopPlayback();
    },
    [],
  );
  async function talk(message: string) {
    interrupt();
    const control = new AbortController();
    active.current = control;
    setLive(true);
    set(message);
    record(true);
    try {
      const resp = await fetch("/api/v1/live", {
        method: "POST",
        signal: control.signal,
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken":
            document.cookie
              .split("; ")
              .find((x) => x.startsWith("csrftoken="))
              ?.split("=")[1] || "",
        },
        body: JSON.stringify({ id: chat?.id, message }),
      });
      if (!resp.ok || !resp.body) throw Error();
      const reader = resp.body.pipeThrough(new TextDecoderStream()).getReader();
      let buffer = "",
        reply = "";
      while (true) {
        const { value, done } = await reader.read();
        if (control.signal.aborted) return;
        if (done) break;
        buffer += value;
        const lines = buffer.split("\n");
        buffer = lines.pop() || "";
        for (const line of lines) {
          const event = JSON.parse(line);
          if (event.error) throw Error();
          if (event.delta) {
            reply += event.delta;
            showCaption(reply);
          }
          if (event.chat) {
            update(event.chat);
            showCaption("");
            if (!autoplay)
              playSpeech(reply, s, chat?.context.speed).catch(() =>
                showCaption("Playback unavailable. Read the captions above."),
              );
            return;
          }
        }
      }
      throw Error();
    } catch {
      if (!control.signal.aborted)
        showCaption(
          "Live replies unavailable. Use Send to try your message normally.",
        );
    } finally {
      if (active.current === control) setLive(false);
    }
  }
  const bottom = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (chat) bottom.current?.scrollIntoView({ block: "nearest" });
  }, [chat]);
  function update(c: RecordData) {
    setChat(c);
    set("");
    record(false);
    if (autoplay)
      playSpeech(c.turns.at(-1).text, s, c.context.speed).catch(() =>
        play(false),
      );
  }
  function sendTurn(message: string) {
    if (message.trim() && !busy && !live)
      send("chat", { id: chat?.id, message, voice }, update);
  }
  const names: Record<string, string> = {
    Natural: "Share the lead",
    Lead: "Tutor leads",
    Follow: "I’ll lead",
    Roleplay: "Role-play",
    Story: "Tell me a story",
    Targeted: "Practice a weak spot",
    News: "Current events",
    Debate: "Debate",
  };
  const pending = s.notes.filter((x) => x.kind === "memory" && !x.confirmed);
  function leave() {
    interrupt();
    stopPlayback();
    if (chat?.context.temporary) send("chat", { id: chat.id, delete: true });
    setChat(undefined);
    showVoice(false);
    end(false);
    set("");
    record(false);
  }
  return (
    <>
      <Title tag={s.ai ? "AI tutor" : "Guided prompts"} title="Conversation">
        {chat && (
          <button className="light" onClick={leave}>
            <ArrowLeft size={16} />
            All conversations
          </button>
        )}
      </Title>
      {!chat ? (
        <div className="grid2">
          <section className="card stack">
            <h2>{s.language === "es" ? "¿De qué hablamos?" : "על מה נדבר?"}</h2>
            {!s.ai && (
              <div className="notice">
                Guided mode offers conversation starters and fixed follow-ups.
                Only the conversation model controls personalized replies.
              </div>
            )}
            <Field
              label="Conversation style"
              value={mode}
              options={(s.ai
                ? s.modes
                : ["Natural", "Lead", "Follow", "News"]
              ).map((k) => [k, names[k]])}
              onChange={setMode}
            />
            {mode === "News" ? (
              s.news.length ? (
                <Field
                  label="Headline"
                  value={story}
                  options={s.news.map((n) => [
                    String(n.id),
                    date(n.published) + " · " + n.title,
                  ])}
                  onChange={setStory}
                />
              ) : (
                <p>
                  No current headlines. An admin can add a story or refresh
                  configured feeds.
                </p>
              )
            ) : (
              <label>
                Topic or scenario · optional
                <input
                  placeholder="Surprise me"
                  maxLength={240}
                  value={topic}
                  onChange={(e) => setTopic(e.target.value)}
                />
              </label>
            )}
            <label className="row">
              <input
                type="checkbox"
                checked={temporary}
                onChange={(e) => temp(e.target.checked)}
              />
              Temporary conversation
            </label>
            <small>
              {((s.capabilities.correction && s.prefs.corrections !== "Off") ||
                (!temporary && s.prefs.memory && s.capabilities.memory)) &&
                "Your message may go to separate providers for feedback or memory suggestions. "}
              {temporary
                ? "No saved progress or memory. Temporary messages are deleted on Finish or logout. Abandoned chats are cleared on your next visit after 24 hours."
                : s.prefs.memory && s.capabilities.memory
                  ? "Confirmed memories can inform your tutor. New suggestions require your approval."
                  : "Personal memory is off. Conversation history is saved."}
            </small>
            <button
              disabled={busy || (mode === "News" && !story)}
              onClick={() =>
                send("chat", { mode, topic, story, temporary }, update)
              }
            >
              Start conversation <Next />
            </button>
          </section>
          <section className="card">
            <div className="row spread">
              <h2>Recent conversations</h2>
              {!!s.chats.length && (
                <button
                  className="link"
                  onClick={() =>
                    confirm(
                      "Clear all transcripts? XP, skill statistics and saved memories will remain.",
                    ) && send("clear-chats", {})
                  }
                >
                  Clear all
                </button>
              )}
            </div>
            {!s.chats.length && (
              <p>Your saved conversations will appear here.</p>
            )}
            {s.chats.map((c) => (
              <div className="line" key={c.id}>
                <div>
                  <button
                    className="link"
                    onClick={() => send("chat", { id: c.id }, update)}
                  >
                    {c.topic}
                  </button>
                  <small>
                    {date(c.updated)} · {names[c.mode]}
                  </small>
                </div>
                <button
                  className="link"
                  aria-label="Delete conversation"
                  onClick={() =>
                    confirm("Delete this conversation?") &&
                    send("chat", { id: c.id, delete: true })
                  }
                >
                  <Trash2 size={16} />
                </button>
              </div>
            ))}
          </section>
        </div>
      ) : (
        <div className="narrow stack chat">
          <div className="row spread">
            <h2>{chat.topic}</h2>
            <button
              className="light"
              onClick={() => {
                play(!autoplay);
                stopPlayback();
              }}
            >
              {autoplay ? <Volume2 size={16} /> : <VolumeX size={16} />}Autoplay{" "}
              {autoplay ? "on" : "off"}
            </button>
          </div>
          {chat.context.story && (
            <a href={chat.context.story.url} target="_blank" rel="noreferrer">
              Source · {date(chat.context.story.date)}
            </a>
          )}
          {chat.context.focus && <strong>Focus · {chat.context.focus}</strong>}
          <small>
            {names[chat.mode]} · {bands[chat.context.level]} ·{" "}
            {chat.context.speed}× ·{" "}
            {s.ai ? "AI-generated replies" : "Scripted replies"}
          </small>
          {chat.turns.map((t: RecordData, i: number) => (
            <div className={"bubble " + t.role} key={i}>
              <div dir="auto">{t.text}</div>
              {t.role === "tutor" && (
                <Audio text={t.text} speed={chat.context.speed} compact />
              )}
              {t.skipped?.length > 0 && (
                <small>
                  Unavailable for this turn · {t.skipped.join(", ")}
                </small>
              )}
              {t.correction && s.prefs.corrections === "Immediate" && (
                <div className="notice">{t.correction}</div>
              )}
            </div>
          ))}
          {caption && (
            <div className="notice" role="status">
              {caption}
            </div>
          )}
          {s.ai &&
            s.account.options.audio &&
            chat.mode !== "News" &&
            !summary && (
              <details
                onToggle={(event) => {
                  const open = event.currentTarget.open;
                  showVoice(open);
                  if (!open) interrupt();
                }}
              >
                <summary>Live voice · captions &amp; spoken replies</summary>
                <small>
                  Speak to send immediately. Uses your conversation route and AI
                  allowance. Live turns skip separate corrections and memory
                  extraction.
                </small>
                <div className="row">
                  {!live && openVoice && (
                    <RecordVoice key={micKey} onText={talk} />
                  )}
                  <button onClick={interrupt}>Interrupt</button>
                </div>
              </details>
            )}
          <div ref={bottom} />
          {!summary ? (
            <div className="compose stack">
              <textarea
                rows={2}
                placeholder={
                  "Write in " + s.pack.name + " or ask for an adjustment…"
                }
                aria-label="Message"
                value={text}
                maxLength={3000}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    sendTurn(text);
                  }
                }}
                onChange={(e) => {
                  set(e.target.value);
                  record(false);
                }}
              />
              <div className="row spread">
                <div className="row">
                  {!openVoice && (
                    <RecordVoice
                      onText={(t) => {
                        set(t);
                        record(true);
                      }}
                    />
                  )}
                  <button
                    className="light"
                    onClick={() => {
                      interrupt();
                      showVoice(false);
                      end(true);
                    }}
                  >
                    Wrap up
                  </button>
                </div>
                <button
                  disabled={busy || live || !text.trim()}
                  onClick={() => sendTurn(text)}
                >
                  Send <Send size={16} />
                </button>
              </div>
              <small>
                Try “más despacio” or “too easy”.{" "}
                {s.transcribe
                  ? "Audio is sent for transcription."
                  : "Your browser may use an external speech service."}
              </small>
            </div>
          ) : (
            <section className="card stack">
              <h2>Session recap</h2>
              <p>
                {Math.floor(chat.turns.length / 2)} replies ·{" "}
                {chat.turns.filter((t: RecordData) => t.voice).length} spoken
              </p>
              {s.prefs.corrections !== "Off" &&
                chat.turns
                  .filter((t: RecordData) => t.correction)
                  .map((t: RecordData, i: number) => (
                    <div className="notice" key={i}>
                      {t.correction}
                    </div>
                  ))}
              {s.prefs.memory && pending.length > 0 && (
                <button className="light" onClick={() => go("library")}>
                  Review memory suggestions ({pending.length})
                </button>
              )}
              <div className="row">
                <button onClick={leave}>Finish</button>
                <button className="light" onClick={() => end(false)}>
                  Keep talking
                </button>
              </div>
            </section>
          )}
        </div>
      )}
    </>
  );
}
