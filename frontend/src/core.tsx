import { recording } from "./audio";
import { createContext, useContext, useState, useRef, useEffect } from "react";
import {
  BookOpen,
  Headphones,
  PenLine,
  Mic,
  Volume2,
  Square,
  Layers,
  ArrowRight,
} from "lucide-react";
export const skills = ["reading", "listening", "writing", "speaking"];
export const icons: Record<string, typeof Mic> = {
  reading: BookOpen,
  listening: Headphones,
  writing: PenLine,
  speaking: Mic,
  vocabulary: Layers,
  journal: PenLine,
};
export const bands = ["Pre-A1", "A1", "A2", "B1", "B2", "C1", "C2"];
export const label = (n?: number | null) =>
  n == null
    ? "Unrated"
    : bands[Math.floor(Math.round(n * 10) / 10)] + " · " + n.toFixed(1);
export const date = (v: string) =>
  new Date(v.length === 10 ? v + "T12:00" : v).toLocaleDateString("en-GB", {
    month: "short",
    day: "numeric",
  });
export const cap = (s: string) => s[0].toUpperCase() + s.slice(1);
export type RecordData = Record<string, any>;
export interface Activity {
  id: number;
  skill: string;
  level: number;
  topic: string;
  prompt: string;
  answer: string;
  item: string;
  created: string;
  score: number | null;
  assisted: boolean;
  feedback: RecordData;
  snapshot: Record<string, number>;
  xp: number;
}
export interface State {
  language: string;
  languages: Record<string, string>;
  pack: RecordData;
  account: RecordData;
  registration: boolean;
  recentCalls: RecordData[];
  services: RecordData;
  name: string;
  admin: boolean;
  ai: boolean;
  capabilities: Record<
    | "conversation"
    | "correction"
    | "exercise"
    | "assessment"
    | "memory"
    | "speech"
    | "transcription",
    boolean
  >;
  transcribe: boolean;
  speech: boolean;
  samples: Record<string, number>;
  practiced: string[];
  prefs: RecordData;
  today: string;
  xp: number;
  level: number | null;
  scores: Record<string, number>;
  usage: number;
  limit: number;
  count: number;
  history: Activity[];
  notes: RecordData[];
  chats: RecordData[];
  tests: RecordData[];
  modes: string[];
  topics: RecordData[];
  resume: RecordData;
  news: RecordData[];
  mastery: {
    topic: string;
    strength: number;
    count: number;
    ready: boolean;
    skill: string;
    due: string;
    streak: number;
  }[];
  series: { day: string; xp: number }[];
}
export async function api(op: string, data?: RecordData | FormData) {
  const csrf =
    document.cookie
      .split("; ")
      .find((x) => x.startsWith("csrftoken="))
      ?.split("=")[1] || "";
  const file = data instanceof FormData;
  const resp = await fetch("/api/" + op, {
    method: data ? "POST" : "GET",
    headers: {
      "X-CSRFToken": csrf,
      ...(file ? {} : { "Content-Type": "application/json" }),
    },
    body: file ? data : data ? JSON.stringify(data) : undefined,
  });
  const out = await resp
    .json()
    .catch(() => ({ detail: "Please reload and try again." }));
  if (!resp.ok) throw Error(out.detail || out[0] || "Something went wrong.");
  return out;
}
export const Studio = createContext<{
  s: State;
  go: (page: string) => void;
  start: (params: RecordData) => void;
  resume: (run: RecordData) => void;
  send: (
    op: string,
    data: RecordData,
    done?: (result: any) => void,
  ) => Promise<void>;
  busy: boolean;
}>({} as any);
export function useStudio() {
  return useContext(Studio);
}
export function Title({
  tag,
  title,
  children,
}: {
  tag: string;
  title: string;
  children?: React.ReactNode;
}) {
  return (
    <header className="title">
      <div>
        <div className="eyebrow">{tag}</div>
        <h1>{title}</h1>
      </div>
      {children}
    </header>
  );
}
export function Next() {
  return <ArrowRight size={17} />;
}
export function Meter({ value }: { value: number }) {
  return (
    <div className="meter">
      <div style={{ width: Math.min(100, Math.max(0, value * 100)) + "%" }} />
    </div>
  );
}
export function Field({
  label: caption,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: (string | string[])[];
  onChange: (v: string) => void;
}) {
  return (
    <label>
      {caption}
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        {options.map((x) =>
          typeof x === "string" ? (
            <option key={x}>{x}</option>
          ) : (
            <option key={x[0]} value={x[0]}>
              {x[1]}
            </option>
          ),
        )}
      </select>
    </label>
  );
}
let currentAudio: HTMLAudioElement | undefined;
let playback = 0;
export function stopPlayback() {
  playback++;
  window.speechSynthesis?.cancel();
  currentAudio?.pause();
}
export async function playSpeech(text: string, s: State, speed: number) {
  stopPlayback();
  const token = playback;
  if (s.speech) {
    const data = await api("speech", { text });
    if (playback !== token) return;
    currentAudio = new window.Audio("data:audio/mpeg;base64," + data.audio);
    currentAudio.playbackRate = speed;
    return currentAudio.play();
  }
  if (!window.speechSynthesis)
    throw Error(
      "Speech playback unavailable. Configure speech synthesis or try another device.",
    );
  const u = new SpeechSynthesisUtterance(text);
  u.lang = s.prefs.dialect;
  u.rate = speed;
  const voices = speechSynthesis.getVoices();
  const voice =
    voices.find((v) => v.lang === u.lang) ||
    voices.find((v) => v.lang.startsWith(s.language));
  if (voice) u.voice = voice;
  return new Promise<void>((resolve, reject) => {
    u.onend = () => resolve();
    u.onerror = (e) =>
      ["interrupted", "canceled"].includes(e.error)
        ? resolve()
        : reject(
            Error(
              "Install a matching system voice or configure speech synthesis.",
            ),
          );
    speechSynthesis.speak(u);
  });
}
export function Audio({
  text,
  speed,
  compact = false,
}: {
  text: string;
  speed?: number;
  compact?: boolean;
}) {
  const { s } = useStudio();
  const [error, setError] = useState("");
  async function play() {
    setError("");
    try {
      await playSpeech(text, s, speed ?? s.prefs.speed);
    } catch (e) {
      setError((e as Error).message);
    }
  }
  return (
    <>
      <button
        type="button"
        className="light"
        onClick={play}
        title="Play audio"
        aria-label="Play audio"
      >
        <Volume2 size={18} />
        {!compact && "Listen"}
      </button>
      {error && <small role="alert">{error}</small>}
    </>
  );
}
export function RecordVoice({
  onText,
  reference,
}: {
  onText: (text: string) => void;
  reference?: string;
}) {
  const { s } = useStudio();
  const [live, set] = useState(false),
    [wait, waiting] = useState(false),
    [error, setError] = useState("");
  const handle = useRef<any>(null);
  useEffect(
    () => () => {
      const r = handle.current;
      if (r) {
        r.onstop = null;
        r.onresult = null;
        r.stream?.getTracks().forEach((t: MediaStreamTrack) => t.stop());
        if (r.state === "recording") r.stop();
        else r.abort?.();
      }
    },
    [],
  );
  async function record() {
    setError("");
    try {
      if (!s.account.options.audio)
        throw Error("Enable audio in Settings before speaking.");
      if (live) {
        handle.current.stop();
        set(false);
        return;
      }
      stopPlayback();
      if (s.transcribe || reference) {
        const stream = await navigator.mediaDevices.getUserMedia({
          audio: true,
        });
        const r = new MediaRecorder(stream);
        handle.current = r;
        const chunks: Blob[] = [];
        r.ondataavailable = (e) => chunks.push(e.data);
        r.onstop = async () => {
          stream.getTracks().forEach((t) => t.stop());
          waiting(true);
          set(false);
          const fd = new FormData();
          const mime = r.mimeType.split(";")[0];
          try {
            fd.append(
              "file",
              await recording(new Blob(chunks, { type: mime })),
              "speech.wav",
            );
            if (reference) {
              fd.append("reference", reference);
              const r = await api("v1/pronunciation", fd);
              onText(
                "Estimated fluency " +
                  r.fluency +
                  "/100. " +
                  (r.prosody == null
                    ? "Stress, rhythm and intonation unavailable for this recording."
                    : "Combined stress, rhythm and intonation " +
                      r.prosody +
                      "/100.") +
                  " " +
                  r.practice
                    .map(
                      (p: RecordData) =>
                        "Try " + p.sound + " in " + p.word + " again.",
                    )
                    .join(" "),
              );
            } else onText((await api("transcribe", fd)).text);
          } catch (e) {
            setError((e as Error).message);
          } finally {
            waiting(false);
          }
        };
        r.start();
        set(true);
        setTimeout(() => {
          if (r.state === "recording") r.stop();
        }, 60000);
      } else {
        const w = window as any;
        const Engine = w.SpeechRecognition || w.webkitSpeechRecognition;
        if (!Engine)
          throw Error(
            "Speech recognition unavailable. Use a supported browser or configure transcription.",
          );
        const r = new Engine();
        handle.current = r;
        r.lang = s.prefs.dialect;
        r.onerror = () => {
          setError(
            "Could not hear you. Check microphone access and speech support.",
          );
          set(false);
        };
        r.onresult = (e: any) => onText(e.results[0][0].transcript);
        r.onend = () => set(false);
        r.start();
        set(true);
      }
    } catch (e) {
      setError((e as Error).message);
      set(false);
    }
  }
  return (
    <div>
      <button
        type="button"
        className={live ? "coral" : "light"}
        disabled={wait}
        onClick={record}
      >
        {live ? <Square size={16} /> : <Mic size={17} />}
        {live ? "Stop" : wait ? "Transcribing…" : "Speak"}
      </button>
      {error && <small role="alert">{error}</small>}
    </div>
  );
}
