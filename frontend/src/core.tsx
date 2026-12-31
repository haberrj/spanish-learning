import type { CookieState } from "./cookies";
import { recording, micProblem, openMicrophone, release } from "./audio";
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
  cookies: CookieState;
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
export async function api(
  op: string,
  data?: RecordData | FormData,
  signal?: AbortSignal,
) {
  const csrf =
    document.cookie
      .split("; ")
      .find((x) => x.startsWith("csrftoken="))
      ?.split("=")[1] || "";
  const file = data instanceof FormData;
  const resp = await fetch("/api/" + op, {
    signal,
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
  cookieSettings: () => void;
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
let playback: AbortController | undefined;
export function stopPlayback() {
  playback?.abort();
  playback = undefined;
}

async function browserVoice(s: State, signal: AbortSignal) {
  const engine = window.speechSynthesis;
  if (!engine || !window.SpeechSynthesisUtterance) return;
  if (!engine.getVoices().length) {
    await new Promise<void>((resolve) => {
      function ready() {
        clearTimeout(timer);
        engine.removeEventListener("voiceschanged", ready);
        signal.removeEventListener("abort", ready);
        resolve();
      }
      const timer = window.setTimeout(ready, 750);
      engine.addEventListener("voiceschanged", ready);
      signal.addEventListener("abort", ready);
    });
  }
  const voices = engine
    .getVoices()
    .filter(
      (v) =>
        (v.localService || s.account.options.audio) &&
        v.lang.toLowerCase().split(/[-_]/)[0] === s.language,
    );
  return (
    voices.find(
      (v) =>
        v.lang.toLowerCase().replace("_", "-") ===
        s.prefs.dialect.toLowerCase(),
    ) ||
    voices.find((v) => v.localService) ||
    voices[0]
  );
}

function speakPart(
  text: string,
  voice: SpeechSynthesisVoice,
  speed: number,
  signal: AbortSignal,
) {
  return new Promise<void>((resolve, reject) => {
    const u = new SpeechSynthesisUtterance(text);
    u.voice = voice;
    u.lang = voice.lang;
    u.rate = speed;
    const finish = (failed = false) => {
      clearTimeout(timer);
      signal.removeEventListener("abort", cancel);
      u.onend = u.onerror = u.onstart = null;
      if (failed) reject(Error("The system voice is unavailable."));
      else resolve();
    };
    const cancel = () => {
      finish();
      speechSynthesis.cancel();
    };
    const timer = window.setTimeout(() => {
      finish(true);
      speechSynthesis.cancel();
    }, 3000);
    signal.addEventListener("abort", cancel);
    u.onstart = () => clearTimeout(timer);
    u.onend = () => finish();
    u.onerror = () => finish(true);
    if (speechSynthesis.paused) speechSynthesis.resume();
    speechSynthesis.speak(u);
  });
}

function playFile(
  data: string,
  type: string,
  speed: number,
  signal: AbortSignal,
) {
  return new Promise<void>((resolve, reject) => {
    if (signal.aborted) {
      resolve();
      return;
    }
    const audio = new window.Audio("data:audio/" + type + ";base64," + data);
    audio.playbackRate = speed;
    const finish = (reason?: unknown) => {
      signal.removeEventListener("abort", cancel);
      audio.onended = audio.onerror = null;
      audio.pause();
      if (reason) reject(reason);
      else resolve();
    };
    const cancel = () => finish();
    signal.addEventListener("abort", cancel);
    audio.onended = () => finish();
    audio.onerror = () => finish(Error("The audio could not be decoded."));
    audio.play().catch(finish);
  });
}

export async function playSpeech(text: string, s: State, speed: number) {
  stopPlayback();
  const controller = (playback = new AbortController());
  const signal = controller.signal;
  if (s.speech) {
    try {
      const data = await api("speech", { text }, signal);
      return await playFile(data.audio, "mpeg", speed, signal);
    } catch (e) {
      if (signal.aborted) return;
      if ((e as Error).name === "NotAllowedError")
        throw Error("Press Listen to allow playback.");
    }
  }
  // Some Chromium builds expose both speech APIs with no installed voices.
  let voice = await browserVoice(s, signal);
  let rest = text.trim();
  while (rest && !signal.aborted) {
    const limit = voice ? 170 : 350;
    let n = rest.length;
    if (n > limit) {
      const cut = rest.lastIndexOf(" ", limit);
      n = cut > 0 ? cut : limit;
    }
    const part = rest.slice(0, n);
    if (voice) {
      try {
        await speakPart(part, voice, speed, signal);
      } catch {
        voice = undefined;
        continue;
      }
    } else {
      try {
        const sample = await api("v1/local-speech", { text: part }, signal);
        await playFile(sample.audio, "wav", speed, signal);
      } catch (e) {
        if (signal.aborted) return;
        throw e;
      }
    }
    rest = rest.slice(n).trimStart();
  }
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
function pronunciationFeedback(r: RecordData) {
  const { pause, emphasis, intonation } = r.observations || {};
  const feedback = [
    pause &&
      "Your longest pause was about " +
        (pause.ms / 1000).toFixed(1) +
        " seconds before “" +
        pause.before +
        "”. Try linking the words on either side.",
    emphasis &&
      "Syllable " +
        emphasis.syllable +
        " sounded loudest in “" +
        emphasis.word +
        "”. Compare the stress with the example.",
    intonation &&
      "Your pitch sounded " +
        intonation +
        " on the final word. Listen for the ending in the example.",
  ].filter(Boolean);
  return (
    "Estimated fluency " +
    r.fluency +
    "/100. " +
    (r.prosody == null
      ? feedback.length
        ? ""
        : "No reliable prosody feedback for this recording."
      : "Combined prosody " + r.prosody + "/100.") +
    " " +
    feedback.join(" ") +
    " " +
    r.practice
      .map((p: RecordData) => "Try " + p.sound + " in " + p.word + " again.")
      .join(" ")
  );
}

// The browser permission and the account privacy preference are separate.
// Access prompts must be triggered by an explicit click, never on page load.
export function RecordVoice({
  onText,
  reference,
  checkOnly = false,
}: {
  onText?: (text: string) => void;
  reference?: string;
  checkOnly?: boolean;
}) {
  const { s, send, busy } = useStudio();
  const allowed = !!s.account.options.audio;
  const [phase, setPhase] = useState<
    "idle" | "opening" | "listening" | "waiting"
  >("idle");
  const [error, setError] = useState("");
  const [status, notify] = useState("");
  const [level, setLevel] = useState(0);
  const control = useRef<{ cancel: () => void; stop: () => void } | null>(null);
  useEffect(
    () => () => {
      control.current?.cancel();
    },
    [allowed, reference, s.language],
  );
  const listening = phase === "listening";

  async function record() {
    if (control.current) {
      if (listening) control.current.stop();
      return;
    }
    stopPlayback();
    setError("");
    notify("");
    setPhase("opening");
    let stream: MediaStream | undefined,
      timeout = 0,
      frame = 0;
    let cleanup = () => {};
    const session = { cancel: () => finish(), stop: () => finish() };
    control.current = session;
    const active = () => control.current === session;
    function finish(reason?: unknown) {
      if (!active()) return;
      control.current = null;
      window.clearTimeout(timeout);
      window.cancelAnimationFrame(frame);
      release(stream);
      cleanup();
      setPhase("idle");
      setLevel(0);
      if (reason) setError(micProblem(reason));
    }
    try {
      stream = await openMicrophone();
      if (!active()) {
        release(stream);
        return;
      }
      if (!allowed) {
        release(stream);
        finish();
        await send("v1/do/privacy", { audio: true }, () =>
          notify(
            checkOnly
              ? "Microphone enabled. Check your input below."
              : "Microphone ready. Press Speak to start.",
          ),
        );
        return;
      }
      if (checkOnly) {
        const ctx = new AudioContext();
        cleanup = () => {
          void ctx.close();
        };
        const meter = ctx.createAnalyser();
        meter.fftSize = 1024;
        ctx.createMediaStreamSource(stream).connect(meter);
        await ctx.resume();
        if (!active()) return;
        const samples = new Float32Array(meter.fftSize);
        let peak = 0;
        function tick() {
          if (!active()) return;
          meter.getFloatTimeDomainData(samples);
          const volume = Math.sqrt(
            samples.reduce((sum, n) => sum + n * n, 0) / samples.length,
          );
          peak = Math.max(peak, volume);
          setLevel(Math.min(100, Math.round(volume * 600)));
          frame = requestAnimationFrame(tick);
        }
        session.stop = () => {
          finish();
          notify(
            peak > 0.005
              ? "Microphone working. Sound detected."
              : "No sound detected. Check the input device and microphone level.",
          );
        };
        setPhase("listening");
        tick();
        timeout = window.setTimeout(session.stop, 8000);
        return;
      }
      if (s.transcribe || reference) {
        if (!window.MediaRecorder)
          throw Error(
            "This browser cannot record audio. Try a current browser with MediaRecorder support.",
          );
        const recorder = new MediaRecorder(stream);
        const chunks: Blob[] = [];
        recorder.ondataavailable = (e) => {
          if (e.data.size) chunks.push(e.data);
        };
        cleanup = () => {
          recorder.onstop = recorder.ondataavailable = recorder.onerror = null;
          if (recorder.state !== "inactive") recorder.stop();
        };
        recorder.onerror = () =>
          finish(Error("Recording failed. Check the microphone and retry."));
        recorder.onstop = async () => {
          release(stream);
          window.clearTimeout(timeout);
          if (!active()) return;
          setPhase("waiting");
          try {
            if (!chunks.length)
              throw Error(
                "Recording too short. Speak for a few seconds and try again.",
              );
            const wav = await recording(
              new Blob(chunks, { type: recorder.mimeType.split(";")[0] }),
            );
            if (!active()) return;
            const form = new FormData();
            form.append("file", wav, "speech.wav");
            if (reference) form.append("reference", reference);
            const result = await api(
              reference ? "v1/pronunciation" : "transcribe",
              form,
            );
            if (!active()) return;
            finish();
            onText?.(reference ? pronunciationFeedback(result) : result.text);
          } catch (e) {
            finish(e);
          }
        };
        session.stop = () => {
          if (recorder.state === "recording") {
            setPhase("waiting");
            recorder.stop();
          }
        };
        recorder.start();
        setPhase("listening");
        timeout = window.setTimeout(session.stop, 60000);
        return;
      }
      // Chrome's recognizer opens its own input. Release the permission probe
      // before starting recognition so it never contends for a hardware device.
      release(stream);
      const w = window as any;
      const Engine = w.SpeechRecognition || w.webkitSpeechRecognition;
      if (!Engine)
        throw Error(
          "Microphone access works, but this browser has no speech recognition. Try Chrome or configure a transcription provider in Admin.",
        );
      const r = new Engine();
      r.lang = s.prefs.dialect;
      r.continuous = false;
      r.interimResults = true;
      let transcript = "";
      cleanup = () => {
        r.onresult = r.onerror = r.onend = null;
        try {
          r.abort();
        } catch {}
      };
      r.onerror = (e: { error: string }) => finish(e.error);
      r.onresult = (e: any) => {
        const results = Array.from(e.results) as any[];
        transcript = results
          .filter((item) => item.isFinal !== false)
          .map((item) => item[0].transcript)
          .join(" ")
          .trim();
      };
      r.onend = () => {
        if (!active()) return;
        finish(transcript ? undefined : "no-speech");
        if (transcript) onText?.(transcript);
      };
      session.stop = () => {
        if (!active()) return;
        setPhase("waiting");
        window.clearTimeout(timeout);
        timeout = window.setTimeout(() => finish("network"), 10000);
        try {
          r.stop();
        } catch (e) {
          finish(e);
        }
      };
      setPhase("listening");
      timeout = window.setTimeout(session.stop, 60000);
      r.start();
    } catch (e) {
      finish(e);
    }
  }
  return (
    <div className="microphone">
      {!allowed && (
        <small>
          Enable audio for this account. Your browser or a configured speech
          service may process recordings. This first check requests permission
          only.
        </small>
      )}
      <button
        type="button"
        className={listening ? "coral" : "light"}
        disabled={
          phase === "opening" || phase === "waiting" || (!listening && busy)
        }
        onClick={record}
      >
        {listening ? <Square size={16} /> : <Mic size={17} />}
        {listening
          ? "Stop"
          : phase === "opening"
            ? "Opening microphone…"
            : phase === "waiting"
              ? reference
                ? "Scoring…"
                : "Transcribing…"
              : !allowed
                ? "Enable microphone"
                : checkOnly
                  ? "Check microphone"
                  : "Speak"}
      </button>
      {listening && checkOnly && (
        <meter
          min={0}
          max={100}
          value={level}
          aria-label="Microphone input level"
        />
      )}
      <small role="status">
        {listening
          ? checkOnly
            ? "Say a few words. This check stays on your device."
            : "Listening…"
          : phase === "opening"
            ? "Choose Allow if your browser asks."
            : status}
      </small>
      {error && <small role="alert">{error}</small>}
    </div>
  );
}
