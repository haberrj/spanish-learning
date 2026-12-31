import { useEffect, useState, ReactNode } from "react";
import { api, Field, RecordData, useStudio } from "./core";

export type Row = RecordData;
const ui: Record<string, string[]> = {
  "Skip to content": ["Saltar al contenido", "דילוג לתוכן"],
  Today: ["Hoy", "היום"],
  Practice: ["Práctica", "תרגול"],
  Lessons: ["Lecciones", "שיעורים"],
  Conversation: ["Conversación", "שיחה"],
  "Level tests": ["Pruebas", "מבחנים"],
  Progress: ["Progreso", "התקדמות"],
  "My library": ["Mi biblioteca", "הספרייה שלי"],
  Settings: ["Configuración", "הגדרות"],
  Classes: ["Clases", "כיתות"],
  Help: ["Ayuda", "עזרה"],
  Operations: ["Administración", "ניהול"],
  Trainers: ["Entrenamiento", "אימון"],
  Language: ["Idioma", "שפה"],
  Theme: ["Tema", "ערכת צבעים"],
  Interface: ["Interfaz", "ממשק"],
  "Sign out": ["Salir", "יציאה"],
  "Sign in": ["Entrar", "כניסה"],
  Username: ["Usuario", "שם משתמש"],
  Password: ["Contraseña", "סיסמה"],
  "Learning plan": ["Plan de estudio", "תוכנית לימודים"],
  "Practice by skill": ["Practicar por habilidad", "תרגול לפי מיומנות"],
  "Daily goal": ["Meta diaria", "מטרה יומית"],
  "Today's plan": ["Plan de hoy", "התוכנית להיום"],
};
export function translate(label: string) {
  const key = document.documentElement.lang;
  return ui[label]?.[key === "he" ? 1 : key === "es" ? 0 : -1] || label;
}
export function Appearance() {
  const { s, send } = useStudio();
  const [theme, change] = useState(
    localStorage.getItem("rumbo.theme") || "system",
  );
  return (
    <section className="card grid3">
      <Field
        label={translate("Language")}
        options={Object.entries(s.languages)}
        value={s.language}
        onChange={(v) =>
          send("language", { language: v }, () => location.reload())
        }
      />
      <Field
        label={translate("Interface")}
        options={[
          ["en", "English"],
          ["es", "Español · beta"],
          ["he", "עברית · beta"],
        ]}
        value={document.documentElement.lang}
        onChange={(v) => {
          localStorage.setItem("rumbo.locale", v);
          location.reload();
        }}
      />
      <Field
        label={translate("Theme")}
        value={theme}
        options={["system", "light", "dark"]}
        onChange={(v) => {
          localStorage.setItem("rumbo.theme", v);
          window.dispatchEvent(new Event("rumbo-theme"));
          change(v);
        }}
      />
    </section>
  );
}

export function download(file: string, text: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([text], { type: "text/plain;charset=utf-8" }),
  );
  a.download = file;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
export function useArea(section: string) {
  const [data, set] = useState<Row>({}),
    [error, fail] = useState(""),
    [status, info] = useState(""),
    [waiting, wait] = useState(false);
  const { s } = useStudio();
  async function load() {
    try {
      set(await api("v1/area/" + section));
    } catch (e) {
      fail((e as Error).message);
    }
  }
  useEffect(() => {
    load();
  }, [section, s.language]);
  async function act(op: string, d: Row = {}, done?: (r: Row) => void) {
    if (waiting) return;
    wait(true);
    fail("");
    info("");
    try {
      const r = await api("v1/do/" + op, d);
      if (r.url) {
        location.assign(r.url);
        return;
      }
      done?.(r);
      info(
        r.added != null
          ? r.added === 1
            ? "1 card added"
            : r.added + " cards added"
          : r.conflicts?.length
            ? "A newer review was kept."
            : "Saved",
      );
      await load();
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }
  return {
    data,
    act,
    waiting,
    notice: (
      <>
        {error && (
          <div role="alert" className="warning">
            {error}
            <button className="link" onClick={() => fail("")}>
              Dismiss
            </button>
          </div>
        )}
        <div role="status">{waiting ? "Working…" : status}</div>
      </>
    ),
  };
}
export type Act = ReturnType<typeof useArea>["act"];
export function Form({
  label,
  submit,
  children,
}: {
  label: string;
  submit: (v: Row) => void;
  children: ReactNode;
}) {
  return (
    <form
      className="stack"
      onSubmit={(e) => {
        e.preventDefault();
        submit(Object.fromEntries(new FormData(e.currentTarget)));
      }}
    >
      {children}
      <button>{label}</button>
    </form>
  );
}
export function Input({
  name,
  label,
  type = "text",
  optional = false,
  value,
}: {
  name: string;
  label: string;
  type?: string;
  optional?: boolean;
  value?: string | number;
}) {
  return (
    <label>
      {label}
      <input
        type={type}
        required={!optional}
        name={name}
        defaultValue={value}
      />
    </label>
  );
}
export function List({
  name,
  label,
  rows,
}: {
  name: string;
  label: string;
  rows: Row[];
}) {
  return (
    <label>
      {label}
      <select name={name} required>
        {rows.map((r) => (
          <option key={r.id} value={r.id}>
            {r.title || r.name}
          </option>
        ))}
      </select>
    </label>
  );
}
export function SelectTabs({
  tabs,
  active,
  set,
}: {
  tabs: string[];
  active: string;
  set: (v: string) => void;
}) {
  return (
    <div className="row">
      {tabs.map((v) => (
        <button
          key={v}
          className={v === active ? "" : "light"}
          aria-pressed={v === active}
          onClick={() => set(v)}
        >
          {v}
        </button>
      ))}
    </div>
  );
}
