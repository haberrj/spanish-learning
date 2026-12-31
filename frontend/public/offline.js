const el = (id) => document.getElementById(id),
  info = (s) => (el("status").textContent = s);
const encoder = new TextEncoder(),
  store = "rumbo.vault";
let data, key, salt;
const random = (n) => crypto.getRandomValues(new Uint8Array(n));
async function derive(s) {
  const pass = el("pass").value;
  if (pass.length < 12) throw Error("Use at least twelve characters.");
  const material = await crypto.subtle.importKey(
    "raw",
    encoder.encode(pass),
    "PBKDF2",
    false,
    ["deriveKey"],
  );
  return crypto.subtle.deriveKey(
    { name: "PBKDF2", salt: s, iterations: 600000, hash: "SHA-256" },
    material,
    { name: "AES-GCM", length: 256 },
    false,
    ["encrypt", "decrypt"],
  );
}
async function write() {
  const iv = random(12);
  const blob = await crypto.subtle.encrypt(
    { name: "AES-GCM", iv },
    key,
    encoder.encode(JSON.stringify(data)),
  );
  localStorage.setItem(
    store,
    JSON.stringify([[...salt], [...iv], [...new Uint8Array(blob)]]),
  );
}
async function api(path, body) {
  const r = await fetch("/api/v1/" + path, {
    method: body ? "POST" : "GET",
    headers: {
      "Content-Type": "application/json",
      "X-CSRFToken":
        document.cookie
          .split("; ")
          .find((x) => x.startsWith("csrftoken="))
          ?.slice(10) || "",
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!r.ok) throw Error("Sign in to sync.");
  return r.json();
}
function ui(root, tag, text, fn) {
  const node = document.createElement(tag);
  node.textContent = text;
  node.dir = "auto";
  if (fn) node.onclick = () => fn().catch((e) => info(e.message));
  root.appendChild(node);
}
function render() {
  el("pass").value = "";
  const root = el("review"),
    lessons = el("lessons");
  root.replaceChildren();
  lessons.replaceChildren();
  const card = data.cards.find((c) => !data.events.some((e) => e.id === c.id));
  if (card) {
    ui(root, "h2", card.front);
    ui(root, "button", "Reveal", async () => {
      root.querySelector("button").remove();
      ui(root, "p", card.back);
      for (const [grade, text] of ["Again", "Hard", "Good", "Easy"].entries())
        ui(root, "button", text, async () => {
          root.replaceChildren();
          data.events.push({
            id: card.id,
            version: card.version,
            grade,
            token: crypto.randomUUID(),
          });
          await write();
          render();
        });
    });
  }
  ui(root, "p", data.events.length + " reviews waiting to sync.");
  for (const lesson of data.topics) {
    ui(lessons, "h3", lesson.topic);
    ui(lessons, "p", lesson.passage);
    ui(lessons, "p", lesson.tip);
  }
}
function action(id, fn) {
  el(id).onclick = () => fn().catch((e) => info(e.message));
}
action("save", async () => {
  if (
    localStorage.getItem(store) &&
    !confirm("Replace this copy and any unsynced reviews?")
  )
    return;
  const state = await api("state");
  if (!state.name) throw Error("Sign in first.");
  const { cards } = await api("area/training");
  const next = random(16),
    k = await derive(next);
  salt = next;
  key = k;
  data = {
    id: state.account.id,
    language: state.language,
    events: [],
    cards: cards.slice(0, 500),
    topics: state.topics,
  };
  await navigator.serviceWorker.register("offline-sw.js");
  await navigator.serviceWorker.ready;
  await write();
  render();
  info("Saved. Reopen this page offline to study.");
});
action("open", async () => {
  if (!localStorage.getItem(store)) throw Error("Download a copy first.");
  const [s, iv, blob] = JSON.parse(localStorage.getItem(store)).map(
    (v) => new Uint8Array(v),
  );
  const k = await derive(s),
    plain = await crypto.subtle.decrypt({ name: "AES-GCM", iv }, k, blob);
  data = JSON.parse(new TextDecoder().decode(plain));
  salt = s;
  key = k;
  render();
  info("Unlocked.");
});
action("sync", async () => {
  if (!data) throw Error("Unlock your copy first.");
  const s = await api("state");
  if (s.account?.id !== data.id || s.language !== data.language)
    throw Error("Use the original account and language.");
  const r = await api("do/sync", { events: data.events });
  data.cards = (await api("area/training")).cards.slice(0, 500);
  data.events = [];
  await write();
  render();
  info("Synchronized. " + r.conflicts.length + " newer server versions kept.");
});
action("clear", async () => {
  if (confirm("Erase offline work?")) {
    localStorage.removeItem(store);
    location.reload();
  }
});
