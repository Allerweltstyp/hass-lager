"use strict";
// Lager – Oberfläche. Bewusst ohne Framework/Build-Schritt: weniger Abhängigkeiten, weniger Pflege.

let $current = document.getElementById("view");
const currentView = () => $current;
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

async function api(path, opts = {}) {
  // cache: "no-store" – Safari soll nach dem Speichern keine alten Daten aus dem Zwischenspeicher zeigen.
  const init = { cache: "no-store", ...opts, headers: { ...(opts.headers || {}) } };
  if (opts.json !== undefined) {
    init.body = JSON.stringify(opts.json);
    init.headers["Content-Type"] = "application/json";
  }
  const res = await fetch("api/" + path, init); // relativ -> funktioniert hinter HA-Ingress
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const d = data.detail;
    throw new Error(typeof d === "string" ? d : "Fehler " + res.status);
  }
  return data;
}

let toastTimer;
function toast(msg) {
  const t = document.getElementById("toast");
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.remove("show"), 2600);
}

// v = Bild-Kennung: ändert sich beim Drehen, damit der Browser nicht das alte Bild aus dem Cache zeigt
const photoUrl = (id, thumb, v = "") => `api/photos/${id}?v=${encodeURIComponent(v)}${thumb ? "&thumb=true" : ""}`;

// Großansicht im Dialog: Ein neues Fenster/Tab hätte in der HA-App keine Anmeldung (401).
// Safari am Mac zeigt in einem LEEREN Datumsfeld das heutige Datum an – das sieht aus, als wäre
// ein Datum eingetragen. Leere Datumsfelder bekommen deshalb die Klasse "date-empty" (Text unsichtbar).
function markDate(el) { el.classList.toggle("date-empty", !el.value); }
for (const ev of ["input", "change"]) document.addEventListener(ev, (e) => {
  if (e.target.matches?.('input[type="date"]')) markDate(e.target);
}, true);
new MutationObserver(() => document.querySelectorAll('input[type="date"]').forEach(markDate))
  .observe(document.body, { childList: true, subtree: true });

document.addEventListener("click", (e) => {
  const a = e.target.closest("[data-zoom]");
  if (!a) return;
  e.preventDefault();
  const dlg = document.getElementById("zoom");
  const id = a.dataset.zoom;
  let v = a.dataset.v || "", changed = false;
  dlg.innerHTML = `<form method="dialog"><img src="${photoUrl(id, false, v)}" alt="">
    <div class="actions">
      <button type="button" class="btn soft" data-rot="-90" aria-label="Nach links drehen">⟲ Links</button>
      <button type="button" class="btn soft" data-rot="90" aria-label="Nach rechts drehen">⟳ Rechts</button>
      <button class="btn" value="close">Schließen</button></div></form>`;
  dlg.querySelectorAll("[data-rot]").forEach((b) => b.onclick = async () => {
    b.disabled = true;
    try {
      v = (await api(`photos/${id}/rotate`, { method: "POST", json: { degrees: Number(b.dataset.rot) } })).v;
      dlg.querySelector("img").src = photoUrl(id, false, v);
      changed = true;
    } catch (err) { toast(err.message); }
    b.disabled = false;
  });
  dlg.onclose = () => { if (changed) route(); };
  dlg.showModal();
});

// PDF-Vorschau in einem Dialog (Computer). Die Datei liegt schon im Browser, daher keine Anmeldung nötig.
function previewPdf(file) {
  const url = URL.createObjectURL(file);
  const dlg = document.getElementById("pdfview");
  const canShare = navigator.canShare && navigator.canShare({ files: [file] });
  dlg.innerHTML = `<form method="dialog">
    <iframe src="${url}#view=FitH" title="PDF-Vorschau"></iframe>
    <div class="actions">
      <a class="btn" href="${url}" download="${esc(file.name)}">⬇️ Herunterladen</a>
      ${canShare ? `<button class="btn soft" type="button" id="pdf-share">Teilen…</button>` : ""}
      <button class="btn ghost" value="close">Schließen</button>
    </div>
    <p class="muted small">Drucken über das Drucker-Symbol der Vorschau oder nach dem Herunterladen –
      mit „Tatsächliche Größe / 100 %“.</p></form>`;
  dlg.querySelector("#pdf-share")?.addEventListener("click", () => shareFile(file));
  dlg.addEventListener("close", () => setTimeout(() => URL.revokeObjectURL(url), 1000), { once: true });
  dlg.showModal();
}

const isComputer = () => matchMedia("(pointer: fine)").matches;

// NFC-Tag einrichten: Die Home-Assistant-App beschreibt den Tag, wir liefern die passende Tag-ID.
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-nfc]");
  if (!b) return;
  const id = "lager-" + b.dataset.nfc;
  const dlg = document.getElementById("ask");
  dlg.innerHTML = `<form method="dialog" class="ask"><h3>📶 NFC-Tag für „${esc(b.dataset.name)}“</h3>
    <p class="muted small">Tag-ID</p>
    <div class="row"><code class="main" id="nfc-id">${esc(id)}</code>
      <button class="btn soft" type="button" id="nfc-copy">Kopieren</button></div>
    <ol class="small">
      <li>In der <b>Home-Assistant-App</b> am Handy: <b>Einstellungen → Tags → Tag hinzufügen</b>.</li>
      <li>Name z. B. „${esc(b.dataset.name)}“, bei <b>Tag-ID</b> die ID oben einfügen → <b>Erstellen</b>.</li>
      <li>Den neuen Tag öffnen → <b>Tag schreiben</b> → Handy an den NFC-Aufkleber halten.</li>
    </ol>
    <p class="muted small">Danach genügt es, das Handy an den Tag zu halten: Du bekommst den Inhalt als
      Benachrichtigung, ein Tipp darauf öffnet ihn hier. Voraussetzung: die Lager-Integration in
      Home Assistant ist eingerichtet.</p>
    <div class="actions end"><button class="btn" value="ok">Fertig</button></div></form>`;
  dlg.querySelector("#nfc-copy").onclick = async () => {
    try { await navigator.clipboard.writeText(id); toast("Tag-ID kopiert"); }
    catch {
      const r = document.createRange(); r.selectNodeContents(dlg.querySelector("#nfc-id"));
      getSelection().removeAllRanges(); getSelection().addRange(r); toast("Markiert – bitte kopieren");
    }
  };
  dlg.onclose = null;
  dlg.showModal();
});

// Direktlinks aus Home Assistant (z. B. Tipp auf die NFC-Benachrichtigung: /<app>/code/L-ABC234).
// Home Assistant teilt der App ihren Unterpfad per Nachricht mit.
if (window.parent !== window) {
  let handled = "";
  window.addEventListener("message", (e) => {
    if (e.source !== window.parent || e.data?.type !== "home-assistant/properties") return;
    const path = e.data.route?.path || "";
    const m = path.match(/^\/code\/([LG]-[A-HJ-NP-Z2-9]{6})\/?$/i);
    if (!m) { handled = ""; return; }
    if (m[0] === handled) return;
    handled = m[0];
    location.hash = "#/code/" + m[1].toUpperCase();
    // Adresse in Home Assistant wieder auf die Startseite der App setzen, damit derselbe Link erneut wirkt
    let base = e.data.route?.prefix || "";
    if (!base) try { base = window.parent.location.pathname.replace(/\/code\/[^/]*\/?$/i, ""); } catch { /* egal */ }
    if (base) window.parent.postMessage({ type: "home-assistant/navigate", path: base, options: { replace: true } }, "*");
  });
  window.parent.postMessage({ type: "home-assistant/subscribe-properties" }, "*");
}

// Datei aus der App heraus weitergeben (Teilen → Drucken / In Dateien sichern) oder herunterladen.
// Wichtig: kein neues Fenster öffnen – das hätte in der HA-App keine Anmeldung.
async function shareFile(file, { download = false } = {}) {
  if (!download && navigator.canShare && navigator.canShare({ files: [file] })) {
    try { await navigator.share({ files: [file], title: file.name }); return; }
    catch (e) { if (e.name === "AbortError") return; }
  }
  const url = URL.createObjectURL(file);
  const a = Object.assign(document.createElement("a"), { href: url, download: file.name });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
}
const fmtDate = (ts) => ts ? new Date(ts * 1000).toLocaleDateString("de-DE") : "";
const fmtDateTime = (ts) => new Date(ts * 1000).toLocaleString("de-DE",
  { dateStyle: "short", timeStyle: "short" });

function qtyBadge(it) {
  if (it.quantity === null || it.quantity === undefined) return "";
  const low = it.min_quantity !== null && it.quantity < it.min_quantity;
  return `<span class="badge ${low ? "low" : ""}">${it.quantity}${it.unit ? " " + esc(it.unit) : "×"}</span>`;
}

function itemRow(it) {
  const img = it.photo_id
    ? `<img class="thumb" loading="lazy" src="${photoUrl(it.photo_id, true, it.photo_v)}" alt="">`
    : `<span class="thumb">▢</span>`;
  const sub = (it.archived_at
    ? ["🗄 archiviert" + (it.archived_reason ? ` (${it.archived_reason})` : ""), it.archived_from ? "zuletzt in " + it.archived_from : ""]
    : [it.location || "ohne Ort", it.lent_to ? "verliehen an " + it.lent_to : ""])
    .filter(Boolean).map(esc).join(" · ");
  return `<li><a class="row" href="#/item/${it.id}">${img}
    <span class="main"><div class="title">${esc(it.name)}</div><div class="sub">${sub}</div></span>
    ${it.archived_at ? "" : qtyBadge(it)}</a></li>`;
}

// Zurück-Schaltfläche oben links: zum übergeordneten Ort bzw. zur vorigen Seite
function backLink(href, label) {
  return `<a class="back" href="${href}">‹ ${esc(label)}</a>`;
}
const backToLoc = (path) => path.length ? backLink(`#/loc/${path[path.length - 1].id}`, path[path.length - 1].name) : backLink("#/loc", "Orte");
document.addEventListener("click", (e) => {
  const a = e.target.closest("a.back[data-history]");
  if (!a) return;
  e.preventDefault();
  history.length > 1 ? history.back() : (location.hash = a.getAttribute("href"));
});

function crumbs(path, linkLast = false) {
  const parts = [`<a href="#/loc">Orte</a>`];
  path.forEach((p, i) => parts.push(i < path.length - 1 || linkLast
    ? `<a href="#/loc/${p.id}">${esc(p.name)}</a>` : `<span>${esc(p.name)}</span>`));
  return `<nav class="crumbs">${parts.join("<span>›</span>")}</nav>`;
}

// Eigene Dialoge statt prompt()/confirm(): die funktionieren nicht zuverlässig in der HA-App.
function ask({ title, text = "", input = false, value = "", placeholder = "", buttons }) {
  return new Promise((resolve) => {
    const dlg = document.getElementById("ask");
    dlg.innerHTML = `<form method="dialog" class="ask"><h3>${esc(title)}</h3>
      ${text ? `<p class="muted">${esc(text)}</p>` : ""}
      ${input ? `<input id="ask-in" value="${esc(value)}" placeholder="${esc(placeholder)}" autocomplete="off">` : ""}
      <div class="actions end">${buttons.map((b, i) =>
        `<button class="btn ${b.cls || ""}" value="${i}">${esc(b.label)}</button>`).join("")}</div></form>`;
    const field = dlg.querySelector("#ask-in");
    dlg.onclose = () => {
      // Ohne Auswahl geschlossen (Escape, Wischen): returnValue ist leer – nicht als erste Schaltfläche werten!
      const b = dlg.returnValue === "" ? null : buttons[Number(dlg.returnValue)];
      resolve(b && b.value !== undefined ? (input && b.value === true ? field.value : b.value) : null);
    };
    dlg.returnValue = "";
    dlg.showModal();
    if (field) { field.focus(); field.select(); }
    if (field) field.onkeydown = (e) => {
      if (e.key === "Enter") { e.preventDefault(); dlg.close(String(buttons.findIndex((b) => b.value === true))); }
    };
  });
}
const confirmDlg = (title, text, okLabel = "Löschen") =>
  ask({ title, text, buttons: [{ label: "Abbrechen", cls: "ghost", value: false }, { label: okLabel, cls: "danger", value: true }] });
const promptDlg = (title, value = "", placeholder = "") =>
  ask({ title, input: true, value, placeholder, buttons: [{ label: "Abbrechen", cls: "ghost" }, { label: "OK", value: true }] });

// ---------------------------------------------------------------- Archiv

const ARCHIVE_REASONS = ["verbraucht", "verkauft", "verschenkt", "entsorgt", "kaputt", "verloren"];

async function archiveDlg(it) {
  const reason = await ask({ title: `„${it.name}“ ins Archiv legen?`,
    text: "Für Dinge, die du nicht mehr hast. Der Eintrag verschwindet aus Orten, Suche und Hinweisen, "
      + "bleibt aber mit Fotos und Verlauf erhalten und lässt sich jederzeit zurückholen. Warum?",
    buttons: [...ARCHIVE_REASONS.map((r) => ({ label: r[0].toUpperCase() + r.slice(1), cls: "soft", value: r })),
      { label: "Ohne Grund", cls: "soft", value: "" }, { label: "Abbrechen", cls: "ghost" }] });
  if (reason === null) return null;
  return api(`items/${it.id}/archive`, { method: "POST", json: { reason } });
}

// Aus dem Archiv holen: Ort wählen (früherer Ort vorgeschlagen) und bei gezählten Dingen die Menge.
async function restoreDlg(it, target) {
  let locId;
  if (target !== undefined) locId = target;
  else {
    const prev = (await locations(true)).find((l) => l.id === it.archived_location_id);
    const choice = prev ? await ask({ title: `„${it.name}“ zurückholen`, text: "Wohin kommt es?",
      buttons: [{ label: "Abbrechen", cls: "ghost" }, { label: "Anderer Ort…", cls: "soft", value: "pick" },
        { label: "Nach „" + prev.name + "“", value: "prev" }] }) : "pick";
    if (!choice) return null;
    if (choice === "prev") locId = prev.id;
    else {
      const r = await pickLocation();
      if (r === undefined) return null;
      locId = r.id ?? null;
    }
  }
  let quantity = null;
  if (it.quantity !== null && it.quantity !== undefined) {
    const q = await ask({ title: "Wie viele hast du jetzt?", input: true, value: String(Math.max(it.min_quantity || 1, 1)),
      buttons: [{ label: "Abbrechen", cls: "ghost" }, { label: "Zurückholen", value: true }] });
    if (q === null) return null;
    quantity = Math.max(0, parseInt(q, 10) || 0);
  }
  return api(`items/${it.id}/restore`, { method: "POST", json: { location_id: locId, quantity } });
}

async function viewArchive(params) {
  const $view = currentView();
  const q = params.get("q") || "";
  $view.innerHTML = `${backLink("#/tags", "Tags")}<h1>🗄 Archiv</h1>
    <p class="muted small">Dinge, die du nicht mehr hast. Brauchst du etwas wieder, öffne es und tippe
      auf „Aus dem Archiv holen“ – Name, Fotos, Barcode und Verlauf sind noch da.</p>
    <div class="search"><input id="q" type="search" placeholder="Im Archiv suchen…" value="${esc(q)}" autocomplete="off" enterkeyhint="search"></div>
    <div id="results"></div>`;
  const input = document.getElementById("q");
  let seq = 0;
  const run = async () => {
    const my = ++seq;
    const data = await api("items?" + new URLSearchParams({ q: input.value.trim(), archived: "true", limit: 200 }));
    const box = $view.querySelector("#results");
    if (my !== seq || !box) return;
    box.innerHTML = data.total
      ? `<h2>${data.total} im Archiv</h2><ul class="list">${data.items.map(itemRow).join("")}</ul>`
      : `<div class="empty">${input.value.trim() ? "Nichts gefunden." : "Das Archiv ist leer. Archivieren kannst du unten auf der Seite eines Gegenstands."}</div>`;
  };
  let timer;
  input.oninput = () => {
    clearTimeout(timer);
    timer = setTimeout(() => {
      history.replaceState(null, "", "#/archive" + (input.value.trim() ? "?q=" + encodeURIComponent(input.value.trim()) : ""));
      run();
    }, 200);
  };
  await run();
}

function subtree(all, rootId) {
  const ids = new Set([rootId]);
  let grew = true;
  while (grew) {
    grew = false;
    for (const l of all) if (l.parent_id !== null && ids.has(l.parent_id) && !ids.has(l.id)) { ids.add(l.id); grew = true; }
  }
  return ids;
}

// ---------------------------------------------------------------- Ort-Auswahl (Dialog)

let locCache = null;
async function locations(force = false) {
  if (!locCache || force) locCache = await api("locations");
  return locCache;
}

function pickLocation({ allowNone = true, exclude = null } = {}) {
  return new Promise(async (resolve) => {
    const dlg = document.getElementById("picker");
    const input = document.getElementById("picker-q");
    const list = document.getElementById("picker-list");
    const everything = await locations(true);
    const skip = exclude === null ? new Set() : subtree(everything, exclude);
    const all = everything.filter((l) => !skip.has(l.id));
    const render = () => {
      const q = input.value.trim().toLowerCase();
      const hits = all.filter((l) => l.path.toLowerCase().includes(q)).slice(0, 200);
      list.innerHTML =
        (allowNone && !q ? `<li><button class="row picker-btn" value="none">— kein Ort —</button></li>` : "") +
        hits.map((l) => `<li><button class="row picker-btn" value="${l.id}">${esc(l.path)}</button></li>`).join("") +
        (q ? `<li><button class="row picker-btn" value="new">＋ Neuer Ort „${esc(input.value.trim())}“</button></li>` : "");
    };
    let result;
    list.onclick = (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      e.preventDefault();
      result = b.value;
      dlg.close();
    };
    dlg.onclose = async () => {
      if (result === "none") return resolve({ id: null, path: "" });
      if (result === "new") {
        const parentHint = await pickParentForNew(input.value.trim());
        return resolve(parentHint);
      }
      const loc = all.find((l) => String(l.id) === result);
      resolve(loc ? { id: loc.id, path: loc.path } : undefined);
    };
    input.value = "";
    input.oninput = render;
    render();
    dlg.showModal();
    input.focus();
  });
}

async function pickParentForNew(name) {
  if (!name) return undefined;
  const where = await ask({ title: `Neuer Ort „${name}“`, text: "Wo soll der Ort liegen?", buttons: [
    { label: "Abbrechen", cls: "ghost" }, { label: "In anderem Ort…", cls: "soft", value: "in" },
    { label: "Oberste Ebene", value: "top" }] });
  if (!where) return undefined;
  let parent = null;
  if (where === "in") {
    const p = await pickLocation({ allowNone: false });
    if (!p) return undefined;
    parent = p.id;
  }
  const loc = await api("locations", { method: "POST", json: { name, parent_id: parent } });
  locCache = null;
  return { id: loc.id, path: loc.path.map((p) => p.name).join(" › ") };
}

// ---------------------------------------------------------------- Ansichten

async function viewSearch(params) {
  const $view = currentView();
  const q = params.get("q") || "";
  const tag = params.get("tag") || "";
  const filter = params.get("filter") || "";
  $view.innerHTML = `
    <div class="search"><input id="q" type="search" placeholder="Was suchst du?" value="${esc(q)}"
      autocomplete="off" enterkeyhint="search"></div>
    <div id="filters" class="chips"></div>
    <div id="results"></div>`;
  const input = document.getElementById("q");
  const stats = await api("stats");
  const filters = document.getElementById("filters");
  const chips = [];
  if (tag) chips.push(`<button class="chip" data-clear="tag">#${esc(tag)} <span class="x">✕</span></button>`);
  if (filter === "lent") chips.push(`<button class="chip warn" data-clear="filter">Verliehen <span class="x">✕</span></button>`);
  else if (filter === "low") chips.push(`<button class="chip warn" data-clear="filter">Nachkaufen <span class="x">✕</span></button>`);
  else {
    if (stats.lent) chips.push(`<a class="chip warn" href="#/?filter=lent">${stats.lent} verliehen</a>`);
    if (stats.low_stock) chips.push(`<a class="chip warn" href="#/?filter=low">${stats.low_stock} nachkaufen</a>`);
    if (stats.reminders) chips.push(`<a class="chip warn" href="#/reminders">🔔 ${stats.reminders} Erinnerung${stats.reminders > 1 ? "en" : ""}</a>`);
  }
  filters.innerHTML = chips.join("");
  filters.onclick = (e) => {
    const c = e.target.closest("[data-clear]");
    if (!c) return;
    params.delete(c.dataset.clear);
    location.hash = "#/?" + params.toString();
  };

  const archiveHint = (n) => n && !filter ? `<div class="actions"><a class="btn ghost" href="#/archive?q=${
    encodeURIComponent(input.value.trim())}">🗄 ${n} ${n > 1 ? "weitere" : "weiterer"} im Archiv</a></div>` : "";
  let seq = 0;
  const run = async () => {
    const my = ++seq;
    const qs = new URLSearchParams({ q: input.value.trim(), limit: 100 });
    if (tag) qs.set("tag", tag);
    if (filter === "lent") qs.set("lent", "true");
    if (filter === "low") qs.set("low_stock", "true");
    const data = await api("items?" + qs);
    if (my !== seq) return;
    const searching = input.value.trim() || tag || filter;
    const box = $view.querySelector("#results");
    if (!box) return;
    if (!data.total) {
      box.innerHTML = stats.items === 0 && !searching
        ? `<div class="empty">Noch nichts erfasst.<br><br><a class="btn" href="#/loc">Orte anlegen</a>
             <a class="btn soft" href="#/new">Gegenstand erfassen</a></div>`
        : `<div class="empty">Nichts gefunden.</div>${archiveHint(data.other)}`;
      return;
    }
    box.innerHTML = `<h2>${searching ? data.total + " Treffer" : "Zuletzt geändert"}</h2>
      <ul class="list">${data.items.map(itemRow).join("")}</ul>${archiveHint(data.other)}`;
  };
  let timer;
  input.oninput = () => {
    clearTimeout(timer);
    timer = setTimeout(() => {
      const p = new URLSearchParams(params);
      input.value.trim() ? p.set("q", input.value.trim()) : p.delete("q");
      history.replaceState(null, "", "#/?" + p.toString());
      run();
    }, 200);
  };
  await run();
  if (!q && !tag && !filter && matchMedia("(pointer:fine)").matches) input.focus();
}

async function viewLocation(id) {
  const $view = currentView();
  if (id === null) {
    const all = await locations(true);
    const top = all.filter((l) => l.parent_id === null);
    const counts = (lid) => all.filter((l) => l.parent_id === lid).length;
    $view.innerHTML = `<h1>Orte</h1>
      ${top.length ? `<ul class="list">${top.map((l) => `<li><a class="row" href="#/loc/${l.id}">
        <span class="thumb">⌂</span><span class="main"><div class="title">${esc(l.name)}</div>
        <div class="sub">${counts(l.id)} Unterorte · ${l.item_count} Gegenstände direkt</div></span>
        <span class="chev">›</span></a></li>`).join("")}</ul>`
        : `<div class="empty">Lege zuerst einen Ort an, z. B. „Haus“, „Keller“ oder „Garage“.</div>`}
      <div class="actions"><button class="btn" id="add-loc">＋ Ort anlegen</button></div>`;
    document.getElementById("add-loc").onclick = () => addLocation(null);
    return;
  }
  const loc = await api("locations/" + id);
  $view.innerHTML = `${backToLoc(loc.path.slice(0, -1))}${crumbs(loc.path)}
    <h1>${esc(loc.name)}</h1>
    ${loc.description ? `<p class="muted">${esc(loc.description)}</p>` : ""}
    <p class="small muted">${loc.total_items} Gegenstände insgesamt · Code ${esc(loc.code)}</p>
    <div class="actions">
      <a class="btn" href="#/new?loc=${loc.id}">＋ Gegenstand</a>
      <button class="btn soft" id="add-sub">＋ Unterort</button>
      <a class="btn soft" href="#/box/${loc.id}">📦 Kisten-Modus</a>
      <button class="btn ghost" id="label-loc">🏷 Etikett</button>
      <button class="btn ghost" data-nfc="${esc(loc.code)}" data-name="${esc(loc.name)}">📶 NFC-Tag</button>
      <button class="btn ghost" id="edit-loc">Bearbeiten</button>
    </div>
    ${loc.children.length ? `<h2>Unterorte</h2><ul class="list">${loc.children.map((c) => `
      <li><a class="row" href="#/loc/${c.id}"><span class="thumb">⌂</span><span class="main">
      <div class="title">${esc(c.name)}</div><div class="sub">${c.child_count ? c.child_count + " Unterorte · " : ""}${c.item_count} Gegenstände</div>
      </span><span class="chev">›</span></a></li>`).join("")}</ul>` : ""}
    ${loc.items.length ? `<h2>Gegenstände</h2><ul class="list">${loc.items.map(itemRow).join("")}</ul>` : ""}
    ${loc.total_items > loc.items.length ? `<div class="actions"><a class="btn ghost"
      href="#/locitems/${loc.id}">Alle ${loc.total_items} Gegenstände inkl. Unterorte</a></div>` : ""}`;
  document.getElementById("add-sub").onclick = () => addLocation(loc.id);
  document.getElementById("edit-loc").onclick = () => editLocation(loc);
  document.getElementById("label-loc").onclick = async () => {
    const all = await locations(true);
    const sub = [...subtree(all, loc.id)];
    const choice = sub.length > 1 ? await ask({ title: "Etiketten drucken", text: `Für „${loc.name}“ allein oder inkl. ${sub.length - 1} Unterorte?`,
      buttons: [{ label: "Abbrechen", cls: "ghost" }, { label: "Inkl. Unterorte", cls: "soft", value: "all" }, { label: "Nur diesen", value: "one" }] }) : "one";
    if (!choice) return;
    labelQueue.add("l", choice === "all" ? sub : [loc.id]);
  };
}

async function viewLocationItems(id) {
  const $view = currentView();
  const [loc, data] = await Promise.all([api("locations/" + id), api(`items?location=${id}&limit=200`)]);
  $view.innerHTML = `${backToLoc(loc.path)}${crumbs(loc.path, true)}<h1>Alles in ${esc(loc.name)}</h1>
    <ul class="list">${data.items.map(itemRow).join("")}</ul>
    ${data.total > data.items.length ? `<p class="muted small">Erste 200 von ${data.total}. Nutze die Suche zum Eingrenzen.</p>` : ""}`;
}

async function addLocation(parentId) {
  const name = await promptDlg(parentId ? "Neuer Unterort" : "Neuer Ort",
    "", parentId ? "z. B. Regal 2, Fach 3, Kiste Elektro" : "z. B. Haus, Keller, Garage");
  if (!name || !name.trim()) return;
  try {
    const loc = await api("locations", { method: "POST", json: { name: name.trim(), parent_id: parentId } });
    locCache = null;
    location.hash = "#/loc/" + loc.id;
  } catch (e) { toast(e.message); }
}

async function editLocation(loc) {
  const choice = await ask({ title: loc.name, buttons: [
    { label: "Umbenennen", cls: "soft", value: "1" }, { label: "Verschieben", cls: "soft", value: "2" },
    { label: "Beschreibung", cls: "soft", value: "3" }, { label: "Löschen", cls: "danger", value: "4" },
    { label: "Abbrechen", cls: "ghost" }] });
  try {
    if (choice === "1") {
      const name = await promptDlg("Neuer Name", loc.name);
      if (name && name.trim()) await api("locations/" + loc.id, { method: "PATCH", json: { name: name.trim() } });
    } else if (choice === "2") {
      const target = await pickLocation({ allowNone: true, exclude: loc.id });
      if (target === undefined) return;
      await api("locations/" + loc.id, { method: "PATCH", json: { move: true, parent_id: target.id } });
    } else if (choice === "3") {
      const d = await promptDlg("Beschreibung", loc.description);
      if (d !== null) await api("locations/" + loc.id, { method: "PATCH", json: { description: d } });
    } else if (choice === "4") {
      if (!await confirmDlg(`„${loc.name}“ löschen?`, "Nur leere Orte können gelöscht werden.")) return;
      await api("locations/" + loc.id, { method: "DELETE" });
      locCache = null;
      location.hash = loc.parent_id ? "#/loc/" + loc.parent_id : "#/loc";
      return;
    } else return;
    locCache = null;
    route();
  } catch (e) { toast(e.message); }
}

async function viewItem(id) {
  const $view = currentView();
  const it = await api("items/" + id);
  const photos = it.photos.map((p) =>
    `<a href="#" data-zoom="${p.id}" data-v="${p.v}"><img src="${photoUrl(p.id, false, p.v)}" loading="lazy"
      class="${p.kind === "receipt" ? "receipt" : ""}" alt="${p.kind === "receipt" ? "Beleg" : "Foto"}"></a>`).join("");
  const facts = [
    ["Barcode", it.barcode], ["Kaufdatum", it.purchase_date && new Date(it.purchase_date).toLocaleDateString("de-DE")],
    ["Preis", it.price !== null && it.price !== undefined ? it.price.toLocaleString("de-DE", { style: "currency", currency: "EUR" }) : ""],
    ["Garantie bis", it.warranty_until && new Date(it.warranty_until).toLocaleDateString("de-DE")],
    ["Verliehen an", it.lent_to && `${it.lent_to} (seit ${fmtDate(it.lent_at)})`],
    ["Code", it.code],
  ].filter(([, v]) => v);
  const archived = it.archived_at !== null && it.archived_at !== undefined;
  $view.innerHTML = `
    ${archived ? backLink("#/archive", "Archiv") : it.location_path.length ? backToLoc(it.location_path) : `<a class="back" href="#/" data-history>‹ Zurück</a>`}
    ${archived ? `<div class="crumbs">im Archiv</div>` : it.location_path.length ? crumbs(it.location_path, true) : `<div class="crumbs">ohne Ort</div>`}
    <h1>${esc(it.name)}</h1>
    ${archived ? `<div class="card archived"><div class="title">🗄 Im Archiv</div>
      <div class="muted small">seit ${fmtDate(it.archived_at)}${it.archived_reason ? " · " + esc(it.archived_reason) : ""}${
        it.archived_from ? " · zuletzt in " + esc(it.archived_from) : ""}</div>
      <div class="actions"><button class="btn" id="restore">↩ Aus dem Archiv holen</button></div></div>` : ""}
    ${it.tags.length ? `<div class="chips">${it.tags.map((t) => `<a class="chip" href="#/?tag=${encodeURIComponent(t)}">#${esc(t)}</a>`).join("")}</div>` : ""}
    ${photos ? `<div class="gallery">${photos}</div>` : ""}
    <div class="actions">
      <label class="btn soft">📷 Foto<input type="file" accept="image/*" id="add-photo" hidden multiple></label>
      ${archived ? "" : `<button class="btn soft" id="move">Verschieben</button>`}
      <a class="btn ghost" href="#/item/${it.id}/edit">Bearbeiten</a>
      <button class="btn ghost" id="label-item">🏷 Etikett</button>
      <button class="btn ghost" data-nfc="${esc(it.code)}" data-name="${esc(it.name)}">📶 NFC-Tag</button>
    </div>
    ${it.quantity !== null && !archived ? `<div class="card qty"><button class="btn soft" data-d="-1" aria-label="weniger">−</button>
      <span class="n" id="qty">${it.quantity}</span><button class="btn soft" data-d="1" aria-label="mehr">+</button>
      <span class="muted">${esc(it.unit)}${it.min_quantity !== null ? ` · Mindestbestand ${it.min_quantity}` : ""}</span></div>` : ""}
    ${it.description ? `<div class="card">${esc(it.description).replace(/\n/g, "<br>")}</div>` : ""}
    ${facts.length ? `<div class="card"><dl class="facts">${facts.map(([k, v]) => `<dt>${k}</dt><dd>${esc(v)}</dd>`).join("")}</dl></div>` : ""}
    ${it.notes ? `<div class="card"><div class="muted small">Notizen</div>${esc(it.notes).replace(/\n/g, "<br>")}</div>` : ""}
    ${it.photos.length ? `<details><summary>Fotos verwalten</summary><ul class="list">${it.photos.map((p, i) => `
      <li class="row"><img class="thumb" src="${photoUrl(p.id, true, p.v)}" alt=""><span class="main">${p.kind === "receipt" ? "Beleg" : "Foto"} ${i + 1}</span>
      <button class="btn ghost" data-rotate="${p.id}" aria-label="Drehen">⟳</button>
      ${i ? `<button class="btn ghost" data-cover="${p.id}">Als Titelbild</button>` : ""}
      <button class="btn danger" data-delphoto="${p.id}">Löschen</button></li>`).join("")}</ul>
      <div class="actions"><label class="btn soft">🧾 Beleg hinzufügen<input type="file" accept="image/*" id="add-receipt" hidden></label></div>
      </details>` : `<div class="actions"><label class="btn ghost">🧾 Beleg hinzufügen<input type="file" accept="image/*" id="add-receipt" hidden></label></div>`}
    <h2>Erinnerungen</h2>
    ${it.reminders.length ? `<ul class="list">${it.reminders.map(reminderRow).join("")}</ul>` : ""}
    <div class="actions"><button class="btn ghost" id="add-rem">🔔 Erinnerung hinzufügen</button></div>
    <h2>Verlauf</h2>
    <ul class="list">${it.history.map((h) => `<li class="row"><span class="main"><div>${esc(h.action)}${h.detail ? ": " + esc(h.detail) : ""}</div>
      <div class="sub">${esc(h.user)} · ${fmtDateTime(h.at)}</div></span></li>`).join("")}</ul>
    <div class="actions end">${archived ? "" : `<button class="btn soft" id="archive">🗄 Archivieren</button>`}
      <button class="btn danger" id="del">Gegenstand löschen</button></div>`;

  const upload = async (files, kind) => {
    for (const f of files) {
      const fd = new FormData();
      fd.append("file", f);
      toast("Lade hoch…");
      try { await api(`items/${id}/photos?kind=${kind}`, { method: "POST", body: fd }); }
      catch (e) { toast(e.message); return; }
    }
    route();
  };
  document.getElementById("label-item").onclick = () => labelQueue.add("i", [it.id]);
  document.getElementById("add-rem").onclick = async () => {
    const data = await reminderDlg();
    if (!data) return;
    try { await api(`items/${id}/reminders`, { method: "POST", json: data }); route(); } catch (e) { toast(e.message); }
  };
  $view.addEventListener("click", (e) => handleReminderClick(e, it.reminders));
  document.getElementById("add-photo").onchange = (e) => upload(e.target.files, "photo");
  document.getElementById("add-receipt").onchange = (e) => upload(e.target.files, "receipt");
  const $restore = document.getElementById("restore");
  if ($restore) $restore.onclick = async () => {
    try { if (await restoreDlg(it)) { toast("Zurück im Lager"); locCache = null; route(); } } catch (e) { toast(e.message); }
  };
  const $archive = document.getElementById("archive");
  if ($archive) $archive.onclick = async () => {
    try { if (await archiveDlg(it)) { toast("Im Archiv"); route(); } } catch (e) { toast(e.message); }
  };
  if (!archived) document.getElementById("move").onclick = async () => {
    const target = await pickLocation();
    if (target === undefined) return;
    await api("items/" + id, { method: "PATCH", json: { location_id: target.id } });
    toast("Verschoben nach " + (target.path || "ohne Ort"));
    route();
  };
  document.getElementById("del").onclick = async () => {
    if (!await confirmDlg(`„${it.name}“ endgültig löschen?`, "Fotos und Verlauf werden ebenfalls gelöscht."
      + (archived ? "" : " Tipp: „Archivieren“ behält alles und lässt sich rückgängig machen."))) return;
    await api("items/" + id, { method: "DELETE" });
    history.back();
  };
  $view.querySelectorAll("[data-d]").forEach((b) => b.onclick = async () => {
    const r = await api(`items/${id}/quantity`, { method: "POST", json: { delta: Number(b.dataset.d) } });
    document.getElementById("qty").textContent = r.quantity;
  });
  $view.querySelectorAll("[data-delphoto]").forEach((b) => b.onclick = async () => {
    if (!await confirmDlg("Foto löschen?")) return;
    await api("photos/" + b.dataset.delphoto, { method: "DELETE" });
    route();
  });
  $view.querySelectorAll("[data-rotate]").forEach((b) => b.onclick = async () => {
    b.disabled = true;
    try { await api(`photos/${b.dataset.rotate}/rotate`, { method: "POST", json: { degrees: 90 } }); route(); }
    catch (err) { toast(err.message); b.disabled = false; }
  });
  $view.querySelectorAll("[data-cover]").forEach((b) => b.onclick = async () => {
    await api(`photos/${b.dataset.cover}/cover`, { method: "POST" });
    route();
  });
}

async function viewEdit(id, params) {
  const $view = currentView();
  const isNew = id === null;
  const it = isNew ? { name: "", description: "", notes: "", barcode: "", unit: "", tags: [], quantity: null,
    min_quantity: null, purchase_date: "", price: null, warranty_until: "", lent_to: "", location_id: null } : await api("items/" + id);
  let loc = { id: it.location_id, path: (it.location_path || []).map((p) => p.name).join(" › ") };
  const presetLoc = params.get("loc");
  if (isNew && presetLoc) {
    const l = (await locations(true)).find((x) => String(x.id) === presetLoc);
    if (l) loc = { id: l.id, path: l.path };
  }
  if (isNew && params.get("barcode")) it.barcode = params.get("barcode");
  const allTags = await api("tags");
  let tags = [...it.tags];
  const counting = it.quantity !== null;
  $view.innerHTML = `${isNew ? "" : `<a class="back" href="#/item/${id}" data-history>‹ Abbrechen</a>`}${isNew ? `<div class="actions end"><a class="btn ghost" href="#/data">⇅ Import & Export</a></div>` : ""}<h1>${isNew ? "Neuer Gegenstand" : "Bearbeiten"}</h1>
    <form class="edit" id="f" autocomplete="off">
      <label for="name">Name *</label><input id="name" required maxlength="300" value="${esc(it.name)}">
      <label>Ort</label><button type="button" class="picker-btn" id="loc" ${it.archived_at ? "disabled" : ""}>${
        it.archived_at ? "🗄 im Archiv – über „Aus dem Archiv holen“ zurücklegen" : esc(loc.path) || "— Ort wählen —"}</button>
      <label for="tagin">Tags</label>
      <div class="chips" id="tagchips"></div>
      <input id="tagin" list="taglist" placeholder="Tag eingeben und Enter / Komma" enterkeyhint="done">
      <datalist id="taglist">${allTags.map((t) => `<option value="${esc(t.name)}">`).join("")}</datalist>
      ${isNew ? `<label>Fotos</label><input type="file" id="photos" accept="image/*" multiple>` : ""}
      <label><input type="checkbox" id="count" ${counting ? "checked" : ""} style="width:auto"> Menge zählen</label>
      <div id="countbox" class="grid2" ${counting ? "" : "hidden"}>
        <div><label for="quantity">Menge</label><input id="quantity" type="number" min="0" inputmode="numeric" value="${it.quantity ?? 1}"></div>
        <div><label for="unit">Einheit</label><input id="unit" placeholder="Stück, m, Rollen…" value="${esc(it.unit)}"></div>
        <div><label for="min_quantity">Mindestbestand</label><input id="min_quantity" type="number" min="0" inputmode="numeric" value="${it.min_quantity ?? ""}"></div>
      </div>
      <label for="description">Beschreibung</label><textarea id="description" rows="2">${esc(it.description)}</textarea>
      <details ${isNew || it.barcode || it.purchase_date || it.price !== null || it.warranty_until || it.lent_to || it.notes ? "open" : ""}>
        <summary>Weitere Angaben</summary>
        <label for="barcode">Barcode / EAN</label>
        <div class="inline"><input id="barcode" inputmode="numeric" value="${esc(it.barcode)}">
          <button type="button" class="btn soft" id="scan-bc" aria-label="Barcode scannen">📷</button></div>
        <label for="purchase_date">Kaufdatum</label><div class="inline"><input id="purchase_date" type="date" value="${esc(it.purchase_date || "")}">
          <button type="button" class="btn ghost" data-clear-date="purchase_date" aria-label="Kaufdatum löschen">✕</button></div>
        <label for="price">Preis (€)</label><input id="price" type="number" step="0.01" min="0" inputmode="decimal" value="${it.price ?? ""}">
        <label for="warranty_until">Garantie bis</label><div class="inline"><input id="warranty_until" type="date" value="${esc(it.warranty_until || "")}">
          <button type="button" class="btn ghost" data-clear-date="warranty_until" aria-label="Garantie-Datum löschen">✕</button></div>
        <label for="lent_to">Verliehen an</label><input id="lent_to" value="${esc(it.lent_to)}">
        <label for="notes">Notizen</label><textarea id="notes" rows="3">${esc(it.notes)}</textarea>
      </details>
      <div class="actions end"><button type="button" class="btn ghost" id="cancel">Abbrechen</button>
        <button class="btn" id="save">Speichern</button></div>
      ${isNew ? `<div class="actions end"><button type="button" class="btn soft" id="save-next">Speichern & nächster am selben Ort</button></div>` : ""}
    </form>`;

  const $ = (x) => document.getElementById(x);
  const renderTags = () => $("tagchips").innerHTML = tags.map((t, i) =>
    `<button type="button" class="chip" data-i="${i}">#${esc(t)} <span class="x">✕</span></button>`).join("");
  renderTags();
  $("tagchips").onclick = (e) => { const b = e.target.closest("[data-i]"); if (b) { tags.splice(+b.dataset.i, 1); renderTags(); } };
  const addTag = () => {
    const parts = $("tagin").value.split(",").map((s) => s.trim()).filter(Boolean);
    for (const p of parts) if (!tags.some((t) => t.toLowerCase() === p.toLowerCase())) tags.push(p);
    $("tagin").value = "";
    renderTags();
  };
  $("tagin").onkeydown = (e) => { if (e.key === "Enter") { e.preventDefault(); addTag(); } };
  $("tagin").oninput = (e) => {
    if (e.target.value.includes(",") || allTags.some((t) => t.name === e.target.value)) addTag();
  };
  $("count").onchange = (e) => $("countbox").hidden = !e.target.checked;
  $("loc").onclick = async () => {
    const r = await pickLocation();
    if (r === undefined) return;
    loc = r;
    $("loc").textContent = loc.path || "— Ort wählen —";
  };
  $("cancel").onclick = () => history.back();
  // Datum löschen: Safari leert Datumsfelder nicht zuverlässig per Skript. Deshalb wird das Feld
  // durch ein neues, leeres ersetzt – und das Löschen zusätzlich für das Speichern gemerkt.
  const clearedDates = new Set();
  $view.querySelectorAll("[data-clear-date]").forEach((b) => b.onclick = (e) => {
    e.preventDefault();
    const old = $(b.dataset.clearDate);
    const fresh = document.createElement("input");
    fresh.type = "date";
    fresh.id = old.id;
    for (const ev of ["input", "change"]) fresh.addEventListener(ev, () => { if (fresh.value) clearedDates.delete(fresh.id); });
    old.replaceWith(fresh);
    markDate(fresh);
    clearedDates.add(fresh.id);
    toast("Datum gelöscht – bitte speichern");
  });
  const dateValue = (id) => (clearedDates.has(id) ? null : $(id).value || null);
  $("scan-bc").onclick = async () => {
    const code = await Scanner.scan({ title: "Barcode scannen" });
    if (!code) return;
    $("barcode").value = code;
  };

  const num = (v) => v === "" ? null : Number(v);
  let next = false;
  if (isNew) $("save-next").onclick = () => { next = true; $("f").requestSubmit(); };
  $("f").onsubmit = async (e) => {
    e.preventDefault();
    addTag();
    const counted = $("count").checked;
    const body = {
      name: $("name").value.trim(), location_id: loc.id, tags,
      description: $("description").value, notes: $("notes").value, barcode: $("barcode").value.trim(),
      quantity: counted ? num($("quantity").value) ?? 0 : null,
      unit: counted ? $("unit").value.trim() : "",
      min_quantity: counted ? num($("min_quantity").value) : null,
      purchase_date: dateValue("purchase_date"), price: num($("price").value),
      warranty_until: dateValue("warranty_until"), lent_to: $("lent_to").value.trim(),
    };
    $("save").disabled = true;
    try {
      const saved = isNew ? await api("items", { method: "POST", json: body })
        : await api("items/" + id, { method: "PATCH", json: body });
      if (isNew) {
        for (const f of $("photos").files) {
          const fd = new FormData();
          fd.append("file", f);
          await api(`items/${saved.id}/photos`, { method: "POST", body: fd }).catch((err) => toast(err.message));
        }
      }
      const kept = ["purchase_date", "warranty_until"].filter((k) => body[k] === null && saved[k]);
      toast(kept.length ? "Achtung: Datum wurde nicht gelöscht" : "Gespeichert");
      if (next) {
        location.hash = "#/new?loc=" + (loc.id ?? "") + "&t=" + Date.now();
      } else if (isNew) {
        history.replaceState(null, "", "#/item/" + saved.id);
        route();
      } else history.back();
    } catch (err) {
      toast(err.message);
      $("save").disabled = false;
    }
  };
  if (isNew) $("name").focus();
}

async function viewTags() {
  const $view = currentView();
  const tags = await api("tags");
  $view.innerHTML = `<div class="actions end"><a class="btn ghost" href="#/labels">🏷 Etiketten drucken${labelQueue.count() ? ` (${labelQueue.count()})` : ""}</a>
    <a class="btn ghost" href="#/archive">🗄 Archiv</a></div><h1>Tags</h1>
    ${tags.length ? `<ul class="list">${tags.map((t) => `<li class="row">
      <a class="main" href="#/?tag=${encodeURIComponent(t.name)}"><div class="title">#${esc(t.name)}</div>
      <div class="sub">${t.item_count} Gegenstände</div></a>
      <button class="btn ghost" data-rename="${t.id}" data-name="${esc(t.name)}">Umbenennen</button>
      <button class="btn danger" data-del="${t.id}" data-name="${esc(t.name)}" aria-label="Löschen">✕</button></li>`).join("")}</ul>`
      : `<div class="empty">Noch keine Tags. Tags vergibst du beim Erfassen eines Gegenstands.</div>`}`;
  $view.onclick = async (e) => {
    const r = e.target.closest("[data-rename]");
    const d = e.target.closest("[data-del]");
    try {
      if (r) {
        const name = await promptDlg("Tag umbenennen (gleicher Name wie ein anderer Tag = zusammenführen)", r.dataset.name);
        if (name && name.trim()) { await api("tags/" + r.dataset.rename, { method: "PATCH", json: { name: name.trim() } }); route(); }
      } else if (d) {
        if (await confirmDlg(`Tag „${d.dataset.name}“ entfernen?`, "Der Tag wird von allen Gegenständen entfernt.")) { await api("tags/" + d.dataset.del, { method: "DELETE" }); route(); }
      }
    } catch (err) { toast(err.message); }
  };
}

// ---------------------------------------------------------------- Scannen

async function viewScan() {
  const $view = currentView();
  $view.innerHTML = `<h1>Scannen</h1>
    <p class="muted">Produkt-Barcode oder Lager-Etikett (QR) scannen.</p>
    <div class="actions"><button class="btn big" id="go">📷 Scannen</button></div>
    <div id="scan-result"></div>`;
  document.getElementById("go").onclick = () => runScan();
  if (scanRequested) { scanRequested = false; runScan(); }
}

// Antippen von „Scannen“ in der Leiste öffnet sofort die Kamera (nicht aber „Zurück“ zur Seite).
let scanRequested = false;
document.querySelector('[data-tab="scan"]').addEventListener("click", () => {
  if (location.hash === "#/scan") runScan(); else scanRequested = true;
});

async function runScan() {
  const code = await Scanner.scan();
  if (!code) return;
  const box = document.getElementById("scan-result");
  if (box) box.innerHTML = `<div class="empty">Suche „${esc(code)}“…</div>`;
  let r;
  try { r = await api("scan/" + encodeURIComponent(code)); } catch (e) { return toast(e.message); }
  if (r.type === "location") return (location.hash = "#/loc/" + r.id);
  if (r.type === "item") return (location.hash = "#/item/" + r.item.id);
  if (r.type === "items" && r.items.length === 1) return (location.hash = "#/item/" + r.items[0].id);
  if (!box) return;
  const newLink = `#/new?barcode=${encodeURIComponent(r.code)}`;
  if (r.type === "items") {
    box.innerHTML = `<h2>${r.items.length} Gegenstände mit diesem Barcode</h2>
      <ul class="list">${r.items.map(itemRow).join("")}</ul>
      <div class="actions"><a class="btn soft" href="${newLink}">＋ Weiteren anlegen</a></div>`;
  } else if (r.type === "unknown") {
    box.innerHTML = `<div class="empty">Etikett ${esc(r.code)} gehört zu keinem Ort oder Gegenstand (mehr).</div>`;
  } else {
    box.innerHTML = `<div class="card"><div class="title">Unbekannter Code</div>
        <div class="muted small">Barcode ${esc(r.code)} ist noch keinem Gegenstand zugeordnet.</div></div>
      <div class="actions"><a class="btn" href="${newLink}">＋ Mit diesem Barcode anlegen</a></div>`;
  }
}

// ---------------------------------------------------------------- Kisten-Modus

const boxLogs = {};

async function viewBox(id) {
  const $view = currentView();
  const loc = await api("locations/" + id);
  const log = (boxLogs[id] = boxLogs[id] || []);
  const auto = localStorage.getItem("lager.boxAuto") !== "0";
  $view.innerHTML = `${backToLoc(loc.path)}${crumbs(loc.path, true)}
    <h1>📦 Einlagern in „${esc(loc.name)}“</h1>
    <p class="muted small">Scanne Gegenstände (Barcode oder Lager-Etikett): Sie werden hierher verschoben,
      bei gezählten Dingen erhöht sich die Menge. Unbekannte Barcodes legst du direkt hier an.</p>
    <div class="actions"><button class="btn big" id="go">📷 Scannen</button></div>
    <label class="small"><input type="checkbox" id="auto" ${auto ? "checked" : ""} style="width:auto">
      Nach jedem Scan automatisch weiterscannen</label>
    <h2>Diese Sitzung</h2>
    <ul class="list" id="log">${log.length ? "" : `<li class="row muted">Noch nichts gescannt.</li>`}</ul>
    <div class="actions"><a class="btn ghost" href="#/loc/${id}">Fertig – zum Ort</a></div>`;
  const $log = document.getElementById("log");
  const render = () => {
    if (!log.length) return;
    $log.innerHTML = log.map((e, i) => `<li class="row"><span class="main"><div>${esc(e.text)}</div>
      <div class="sub">${esc(e.sub || "")}</div></span>
      ${e.undo && !e.undone ? `<button class="btn ghost" data-undo="${i}">Rückgängig</button>` : e.undone ? `<span class="muted small">rückgängig</span>` : ""}</li>`).join("");
  };
  render();
  $log.onclick = async (e) => {
    const b = e.target.closest("[data-undo]");
    if (!b) return;
    const entry = log[+b.dataset.undo];
    try { await entry.undo(); entry.undone = true; render(); } catch (err) { toast(err.message); }
  };
  document.getElementById("auto").onchange = (e) => localStorage.setItem("lager.boxAuto", e.target.checked ? "1" : "0");

  const store = async (item) => {
    if (item.archived_at) {
      const r = await restoreDlg(item, id);
      if (!r) return null;
      return { text: `↩ ${item.name}`, sub: "aus dem Archiv geholt",
        undo: () => api(`items/${item.id}/archive`, { method: "POST", json: { reason: item.archived_reason } }) };
    }
    if (item.location_id !== id) {
      const before = item.location_id;
      await api("items/" + item.id, { method: "PATCH", json: { location_id: id } });
      return { text: `↪ ${item.name}`, sub: `hierher verschoben (vorher: ${item.location || "ohne Ort"})`,
        undo: () => api("items/" + item.id, { method: "PATCH", json: { location_id: before } }) };
    }
    if (item.quantity !== null) {
      const r = await api(`items/${item.id}/quantity`, { method: "POST", json: { delta: 1 } });
      return { text: `＋1 ${item.name}`, sub: `jetzt ${r.quantity}${item.unit ? " " + item.unit : ""}`,
        undo: () => api(`items/${item.id}/quantity`, { method: "POST", json: { delta: -1 } }) };
    }
    return { text: `✓ ${item.name}`, sub: "ist schon hier" };
  };

  const once = async () => {
    const code = await Scanner.scan({ title: `Einlagern in „${loc.name}“` });
    if (!code) return false;
    const r = await api("scan/" + encodeURIComponent(code));
    let entry = null;
    if (r.type === "item") entry = await store(r.item);
    else if (r.type === "items") {
      let item = r.items.find((x) => x.location_id === id) || (r.items.length === 1 ? r.items[0] : null)
        || (r.items.filter((x) => !x.archived_at).length === 1 ? r.items.find((x) => !x.archived_at) : null);
      if (!item) {
        const pick = await ask({ title: "Welcher Gegenstand?", text: `Mehrere Gegenstände haben den Barcode ${r.code}.`,
          buttons: [{ label: "Abbrechen", cls: "ghost" }, ...r.items.slice(0, 4).map((x) => ({ label: `${x.name} (${x.location || "ohne Ort"})`, cls: "soft", value: x.id }))] });
        item = r.items.find((x) => x.id === pick);
      }
      if (item) entry = await store(item);
    } else if (r.type === "location") {
      entry = { text: `Ort-Etikett: ${r.path}`, sub: "Orte werden im Kisten-Modus nicht verschoben" };
    } else if (r.type === "unknown") {
      entry = { text: `Unbekanntes Etikett ${r.code}` };
    } else {
      const name = await ask({ title: "Neuer Gegenstand", text: `Barcode ${r.code}`,
        input: true, value: "", placeholder: "Name",
        buttons: [{ label: "Überspringen", cls: "ghost" }, { label: "Anlegen", value: true }] });
      if (name && name.trim()) {
        const item = await api("items", { method: "POST", json: { name: name.trim(), barcode: r.code, location_id: id } });
        entry = { text: `★ ${item.name}`, sub: "neu angelegt",
          undo: () => api("items/" + item.id, { method: "DELETE" }) };
      }
    }
    if (entry) { log.unshift(entry); render(); toast(entry.text); }
    return true;
  };

  const go = async () => {
    try {
      while (await once()) {
        if (!document.getElementById("auto")?.checked || !location.hash.startsWith("#/box/" + id)) break;
      }
    } catch (e) { toast(e.message); }
  };
  document.getElementById("go").onclick = go;
}

// ---------------------------------------------------------------- Etiketten

const labelQueue = {
  get() {
    try { return { l: [], i: [], ...JSON.parse(localStorage.getItem("lager.labels") || "{}") }; }
    catch { return { l: [], i: [] }; }
  },
  save(q) { localStorage.setItem("lager.labels", JSON.stringify(q)); },
  count() { const q = this.get(); return q.l.length + q.i.length; },
  add(kind, ids) {
    const q = this.get();
    for (const x of ids) if (!q[kind].includes(x)) q[kind].push(x);
    this.save(q);
    toast(`Auf der Druckliste: ${this.count()} Etikett(en) – unter Tags › Etiketten drucken`);
  },
};

async function viewLabels() {
  const $view = currentView();
  const q = labelQueue.get();
  const [all, presets, items] = await Promise.all([
    locations(true), api("labels/presets"),
    Promise.all(q.i.map((id) => api("items/" + id).catch(() => null))),
  ]);
  const locs = q.l.map((id) => all.find((l) => l.id === id)).filter(Boolean);
  const its = items.filter(Boolean);
  const cfg = { preset: "3474", skip: 0, outline: false, cols: 3, rows: 8, width: 70, height: 37, left: 0, top: 0.5, hgap: 0, vgap: 0,
    ...JSON.parse(localStorage.getItem("lager.labelCfg") || "{}") };
  const num = (k, label, step = "0.1") => `<div><label for="c-${k}">${label}</label>
    <input id="c-${k}" type="number" step="${step}" min="0" value="${cfg[k]}" inputmode="decimal"></div>`;
  $view.innerHTML = `<a class="back" href="#/tags" data-history>‹ Zurück</a><h1>Etiketten drucken</h1>
    <ul class="list">${locs.map((l) => `<li class="row"><span class="thumb">⌂</span><span class="main">
        <div class="title">${esc(l.name)}</div><div class="sub">${esc(l.path)} · ${esc(l.code)}</div></span>
        <button class="btn ghost" data-rm="l:${l.id}" aria-label="Entfernen">✕</button></li>`).join("")}
      ${its.map((it) => `<li class="row"><span class="thumb">▢</span><span class="main">
        <div class="title">${esc(it.name)}</div><div class="sub">${esc(it.code)}</div></span>
        <button class="btn ghost" data-rm="i:${it.id}" aria-label="Entfernen">✕</button></li>`).join("")}
      ${locs.length + its.length ? "" : `<li class="row muted">Die Druckliste ist leer. Füge Etiketten über „🏷 Etikett“ bei
        Orten und Gegenständen hinzu.</li>`}</ul>
    <div class="actions"><button class="btn soft" id="add-all">Alle Orte hinzufügen</button>
      ${locs.length + its.length ? `<button class="btn ghost" id="clear">Liste leeren</button>` : ""}</div>
    <form class="edit" id="cfg">
      <label for="c-preset">Etikettenbogen (A4)</label>
      <select id="c-preset">${presets.map((p) => `<option value="${p.id}" ${cfg.preset === p.id ? "selected" : ""}>${esc(p.name)}</option>`).join("")}
        <option value="custom" ${cfg.preset === "custom" ? "selected" : ""}>Eigene Maße…</option></select>
      <div id="custom" class="grid2" ${cfg.preset === "custom" ? "" : "hidden"}>
        ${num("cols", "Spalten", "1")}${num("rows", "Zeilen", "1")}${num("width", "Breite (mm)")}${num("height", "Höhe (mm)")}
        ${num("left", "Rand links (mm)")}${num("top", "Rand oben (mm)")}${num("hgap", "Abstand waagrecht (mm)")}${num("vgap", "Abstand senkrecht (mm)")}
      </div>
      <label for="c-skip">Bereits benutzte Etiketten überspringen (angebrochener Bogen)</label>
      <input id="c-skip" type="number" min="0" step="1" value="${cfg.skip}" inputmode="numeric">
      <label><input type="checkbox" id="c-outline" ${cfg.outline ? "checked" : ""} style="width:auto">
        Rahmen drucken (für einen Probedruck auf Normalpapier)</label>
    </form>
    <div class="actions"><button class="btn big" id="pdf">📄 Vorschau & Drucken</button></div>
    <p class="muted small">Tipp: Erst auf Normalpapier probedrucken und gegen den Bogen halten. Beim Drucken
      „Tatsächliche Größe / 100 %“ wählen, nicht „An Seite anpassen“.</p>`;

  const $ = (x) => document.getElementById(x);
  const update = () => {
    cfg.preset = $("c-preset").value;
    for (const k of ["cols", "rows", "width", "height", "left", "top", "hgap", "vgap"]) cfg[k] = Number($("c-" + k).value) || 0;
    cfg.skip = Math.max(0, parseInt($("c-skip").value, 10) || 0);
    cfg.outline = $("c-outline").checked;
    $("custom").hidden = cfg.preset !== "custom";
    localStorage.setItem("lager.labelCfg", JSON.stringify(cfg));
    const p = new URLSearchParams({ l: locs.map((l) => l.id).join(","), i: its.map((i) => i.id).join(","),
      preset: cfg.preset, skip: cfg.skip, outline: cfg.outline });
    if (cfg.preset === "custom") for (const k of ["cols", "rows", "width", "height", "left", "top", "hgap", "vgap"]) p.set(k, cfg[k]);
    prepare("api/labels.pdf?" + p);
  };
  // Das PDF wird schon im Hintergrund erstellt, sobald sich etwas ändert. So reicht ein Tippen,
  // und iOS erlaubt das Teilen-Menü (es muss direkt auf ein Tippen folgen).
  let pdfFile = null, pdfError = "", seq = 0, timer;
  const btn = $("pdf");
  const setBtn = () => {
    const empty = !(locs.length + its.length);
    btn.disabled = !empty && !pdfFile && !pdfError;
    btn.textContent = empty || pdfFile || pdfError ? "📄 Vorschau & Drucken" : "Erstelle PDF…";
  };
  const prepare = (url) => {
    pdfFile = null; pdfError = "";
    const mine = ++seq;
    setBtn();
    if (!(locs.length + its.length)) return;
    clearTimeout(timer);
    timer = setTimeout(async () => {
      try {
        const res = await fetch(url);
        if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || "Fehler " + res.status);
        const file = new File([await res.blob()], "lager-etiketten.pdf", { type: "application/pdf" });
        if (mine === seq) pdfFile = file;
      } catch (e) {
        if (mine === seq) pdfError = typeof e.message === "string" ? e.message : "PDF konnte nicht erstellt werden";
      }
      if (mine === seq && btn.isConnected) setBtn();
    }, 350);
  };
  btn.onclick = () => {
    if (!(locs.length + its.length)) return toast("Die Druckliste ist leer.");
    if (pdfError) return toast(pdfError);
    if (!pdfFile) return;
    // Computer (Maus/Trackpad): Vorschau in der App. Handy/Tablet: Teilen-Menü mit Vorschau & Drucken.
    if (matchMedia("(pointer: fine)").matches) previewPdf(pdfFile);
    else shareFile(pdfFile);
  };
  $("cfg").oninput = update;
  update();
  $view.onclick = (e) => {
    const rm = e.target.closest("[data-rm]");
    if (rm) {
      const [k, id] = rm.dataset.rm.split(":");
      const cur = labelQueue.get();
      cur[k] = cur[k].filter((x) => x !== Number(id));
      labelQueue.save(cur);
      route();
    } else if (e.target.id === "clear") { labelQueue.save({ l: [], i: [] }); route(); }
    else if (e.target.id === "add-all") { labelQueue.add("l", all.map((l) => l.id)); route(); }
  };
}


// ---------------------------------------------------------------- Erinnerungen

const REPEATS = { "": "einmalig", weekly: "wöchentlich", monthly: "monatlich", quarterly: "vierteljährlich",
  halfyear: "halbjährlich", yearly: "jährlich" };
const isoToday = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
const fmtIso = (d) => d ? d.split("-").reverse().join(".") : "";

function reminderRow(r, withItem = false) {
  const today = isoToday();
  const state = r.due < today ? `<span class="badge low">überfällig</span>` : r.due === today ? `<span class="badge low">heute</span>` : "";
  return `<li class="row"><span class="main">
      ${withItem ? `<a href="#/item/${r.item_id}"><div class="title">${esc(r.name)}</div></a>` : ""}
      <div>🔔 ${esc(r.text)} ${state}</div>
      <div class="sub">${fmtIso(r.due)}${r.repeat ? " · " + REPEATS[r.repeat] : ""}${withItem && r.location ? " · " + esc(r.location) : ""}</div></span>
    <button class="btn soft" data-rem-done="${r.id}" title="Erledigt">✓</button>
    <button class="btn ghost" data-rem-edit="${r.id}" aria-label="Bearbeiten">✎</button>
    <button class="btn danger" data-rem-del="${r.id}" aria-label="Löschen">✕</button></li>`;
}

function reminderDlg(r = null) {
  return new Promise((resolve) => {
    const dlg = document.getElementById("ask");
    dlg.innerHTML = `<form method="dialog" class="ask edit"><h3>${r ? "Erinnerung ändern" : "Neue Erinnerung"}</h3>
      <label for="rem-text">Woran erinnern?</label>
      <input id="rem-text" maxlength="200" placeholder="z. B. Batterie wechseln, prüfen lassen…" value="${esc(r?.text || "")}" required>
      <label for="rem-due">Wann?</label><input id="rem-due" type="date" value="${esc(r?.due || "")}" required>
      <label for="rem-repeat">Wiederholen</label>
      <select id="rem-repeat">${Object.entries(REPEATS).map(([k, v]) =>
        `<option value="${k}" ${(r?.repeat || "") === k ? "selected" : ""}>${v}</option>`).join("")}</select>
      <p class="muted small">Am Stichtag kommt die Erinnerung über Home Assistant (Lager-Integration).
        „✓ Erledigt“ schiebt wiederkehrende Erinnerungen auf den nächsten Termin.</p>
      <div class="actions end"><button class="btn ghost" value="cancel" formnovalidate>Abbrechen</button>
        <button class="btn" value="ok">Speichern</button></div></form>`;
    dlg.onclose = () => resolve(dlg.returnValue === "ok" ? {
      text: dlg.querySelector("#rem-text").value.trim(), due: dlg.querySelector("#rem-due").value,
      repeat: dlg.querySelector("#rem-repeat").value } : null);
    dlg.returnValue = "";
    dlg.showModal();
    dlg.querySelector("#rem-text").focus();
  });
}

async function handleReminderClick(e, list) {
  const done = e.target.closest("[data-rem-done]");
  const edit = e.target.closest("[data-rem-edit]");
  const del = e.target.closest("[data-rem-del]");
  if (!done && !edit && !del) return;
  try {
    if (done) {
      const r = list.find((x) => x.id === Number(done.dataset.remDone));
      await api(`reminders/${r.id}/done`, { method: "POST" });
      toast(r.repeat ? "Erledigt – nächster Termin gesetzt" : "Erledigt");
    } else if (edit) {
      const r = list.find((x) => x.id === Number(edit.dataset.remEdit));
      const data = await reminderDlg(r);
      if (!data) return;
      await api("reminders/" + r.id, { method: "PATCH", json: data });
    } else {
      if (!await confirmDlg("Erinnerung löschen?")) return;
      await api("reminders/" + del.dataset.remDel, { method: "DELETE" });
    }
    route();
  } catch (err) { toast(err.message); }
}

async function viewReminders() {
  const $view = currentView();
  const list = await api("reminders?days=60");
  $view.innerHTML = `${backLink("#/", "Suche")}<h1>Erinnerungen</h1>
    <p class="muted small">Fällig und in den nächsten 60 Tagen. Neue Erinnerungen legst du beim Gegenstand an.</p>
    ${list.length ? `<ul class="list">${list.map((r) => reminderRow(r, true)).join("")}</ul>`
      : `<div class="empty">Keine anstehenden Erinnerungen.</div>`}`;
  $view.addEventListener("click", (e) => handleReminderClick(e, list));
}

// ---------------------------------------------------------------- Direktlink per Code

async function openCode(code) {
  const r = await api("scan/" + encodeURIComponent(code));
  if (r.type === "location") return location.replace("#/loc/" + r.id);
  if (r.type === "item") return location.replace("#/item/" + r.item.id);
  currentView().innerHTML = `<div class="empty">Der Code ${esc(code)} gehört zu keinem Ort oder Gegenstand (mehr).</div>`;
}

// ---------------------------------------------------------------- Import & Export

async function download(path, fallbackName, btn) {
  const label = btn.textContent;
  btn.disabled = true;
  btn.textContent = "Wird erstellt…";
  try {
    const res = await fetch(path);
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || "Fehler " + res.status);
    const name = (res.headers.get("Content-Disposition") || "").match(/filename="?([^";]+)"?/)?.[1] || fallbackName;
    const blob = await res.blob();
    btn.textContent = label;
    await shareFile(new File([blob], name, { type: blob.type }), { download: isComputer() });
  } catch (e) {
    toast(e.message || "Export fehlgeschlagen");
  } finally {
    btn.disabled = false;
    btn.textContent = label;
  }
}

async function upload(path, file) {
  const body = new FormData();
  body.append("file", file);
  const res = await fetch("api/" + path, { method: "POST", body });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Fehler " + res.status);
  return data;
}

const CSV_TEMPLATE = "\ufeffName;Ort;Tags;Menge;Einheit;Mindestbestand;Barcode;Beschreibung;Notizen;Kaufdatum;Preis;Garantie bis\r\n" +
  "Akkuschrauber;Haus › Keller › Werkbank;Werkzeug, Akku;;;;;18 V, mit zwei Akkus;Ladegerät liegt daneben;15.03.2024;89,99;15.03.2026\r\n" +
  "AA-Batterien;Haus › Flur › Schublade;Batterien;12;Stück;4;;Mignon;;;;\r\n";

async function viewData() {
  const $view = currentView();
  const stats = await api("stats").catch(() => null);
  $view.innerHTML = `${backLink("#/new", "Neu")}<h1>Import & Export</h1>
    <h2>Exportieren</h2>
    <div class="card">
      <div class="title">Tabelle (CSV)</div>
      <p class="muted small">Alle Gegenstände mit Ort, Tags, Menge, Kaufdatum, Preis, Garantie und Verleih –
        z. B. für die Hausratversicherung. Öffnet sich in Excel oder Numbers.</p>
      <div class="actions"><button class="btn" id="exp-csv">⬇️ Tabelle exportieren</button></div>
    </div>
    <div class="card">
      <div class="title">Komplettpaket (ZIP)</div>
      <p class="muted small">Alles inkl. Fotos und Belegen – als eigene Sicherung oder zum Umziehen.
        Kann je nach Anzahl der Fotos groß werden; am besten am Computer.</p>
      <div class="actions"><button class="btn soft" id="exp-zip">⬇️ Alles exportieren</button></div>
    </div>
    <h2>Importieren</h2>
    <div class="card">
      <div class="title">Tabelle einlesen (CSV)</div>
      <p class="muted small">Erste Zeile mit Überschriften, mindestens <b>Name</b>. Erkannt werden u. a. Ort
        (z. B. „Haus › Keller › Regal 2“ – fehlende Orte werden angelegt), Tags (mit Komma getrennt), Menge,
        Einheit, Mindestbestand, Barcode, Beschreibung, Notizen, Kaufdatum, Preis, Garantie bis. Zeilen mit einem
        vorhandenen <b>Code</b> (aus einem Export) werden aktualisiert statt neu angelegt – dabei leert eine
        leere Zelle das Feld (z. B. Kaufdatum löschen), eine fehlende Spalte lässt es unverändert.
        Du siehst vorher eine Vorschau.</p>
      <div class="actions">
        <label class="btn">📄 Datei wählen<input type="file" id="imp-csv" accept=".csv,.txt,text/csv" hidden></label>
        <button class="btn ghost" id="tpl">Vorlage</button>
      </div>
      <div id="imp-result"></div>
    </div>
    <div class="card">
      <div class="title">Komplettpaket zurückspielen (ZIP)</div>
      <p class="muted small">Stellt einen Export „Alles exportieren“ wieder her – nur in ein <b>leeres</b> Lager,
        damit nichts überschrieben wird.${stats && stats.items + stats.locations ? " Dein Lager ist nicht leer." : ""}</p>
      <div class="actions"><label class="btn soft">📦 Paket wählen<input type="file" id="imp-zip" accept=".zip,application/zip" hidden></label></div>
    </div>`;
  const $ = (x) => document.getElementById(x);
  $("exp-csv").onclick = (e) => download("api/export/items.csv", "lager.csv", e.currentTarget);
  $("exp-zip").onclick = (e) => download("api/export/full.zip", "lager-komplett.zip", e.currentTarget);
  $("tpl").onclick = () => shareFile(new File([CSV_TEMPLATE], "lager-vorlage.csv", { type: "text/csv" }), { download: isComputer() });

  const $res = $("imp-result");
  $("imp-csv").onchange = async (e) => {
    const file = e.target.files[0];
    e.target.value = "";
    if (!file) return;
    $res.innerHTML = `<p class="muted">Lese „${esc(file.name)}“…</p>`;
    try {
      const r = await upload("import/csv", file);
      const errs = r.error_count ? `<p class="small"><b>${r.error_count} Zeilen werden übersprungen:</b></p>
        <ul class="small">${r.errors.map((x) => `<li>Zeile ${x.line}: ${esc(x.message)}</li>`).join("")}
        ${r.error_count > r.errors.length ? `<li>…</li>` : ""}</ul>` : "";
      $res.innerHTML = `<div class="card">
        <p><b>${r.rows}</b> Zeilen erkannt: <b>${r.create}</b> neu, <b>${r.update}</b> aktualisiert.</p>
        <p class="small muted">Erkannte Spalten: ${esc(r.columns.join(", "))}</p>
        ${r.sample.length ? `<p class="small muted">z. B. ${esc(r.sample.join(", "))}</p>` : ""}
        ${r.new_locations.length ? `<p class="small">Neue Orte (${r.new_locations.length}):</p>
          <ul class="small">${r.new_locations.slice(0, 15).map((x) => `<li>${esc(x)}</li>`).join("")}
          ${r.new_locations.length > 15 ? `<li>… und ${r.new_locations.length - 15} weitere</li>` : ""}</ul>` : ""}
        ${errs}
        ${r.rows ? `<div class="actions"><button class="btn" id="imp-apply">Übernehmen</button>
          <button class="btn ghost" id="imp-cancel">Abbrechen</button></div>` : ""}</div>`;
      if (!r.rows) return;
      $("imp-cancel").onclick = () => ($res.innerHTML = "");
      $("imp-apply").onclick = async (ev) => {
        ev.currentTarget.disabled = true;
        try {
          const done = await upload("import/csv?apply=true", file);
          $res.innerHTML = `<div class="card"><p>✅ ${done.create} Gegenstände angelegt, ${done.update} aktualisiert${
            done.new_locations.length ? `, ${done.new_locations.length} Orte angelegt` : ""}.</p>
            <p class="small muted">Vorher wurde automatisch eine Sicherung angelegt.</p></div>`;
        } catch (err) { toast(err.message); ev.currentTarget.disabled = false; }
      };
    } catch (err) { $res.innerHTML = ""; toast(err.message); }
  };
  $("imp-zip").onchange = async (e) => {
    const file = e.target.files[0];
    e.target.value = "";
    if (!file) return;
    if (!(await confirmDlg("Komplettpaket einspielen?", `„${file.name}“ wird in das leere Lager übernommen.`, "Einspielen"))) return;
    toast("Wird eingespielt…");
    try {
      const r = await upload("import/full", file);
      toast(`Fertig: ${r.items} Gegenstände, ${r.locations} Orte, ${r.photos} Fotos`);
      location.hash = "#/loc";
    } catch (err) { toast(err.message); }
  };
}

// ---------------------------------------------------------------- Router

async function route() {
  const hash = location.hash.slice(1) || "/";
  const [path, query] = hash.split("?");
  const params = new URLSearchParams(query || "");
  const parts = path.split("/").filter(Boolean);
  const tab = { loc: "loc", locitems: "loc", box: "loc", new: "new", tags: "tags", labels: "tags", data: "new", archive: "tags", scan: "scan", code: "scan" }[parts[0]] || "search";
  document.querySelectorAll(".tabbar a").forEach((a) => a.classList.toggle("active", a.dataset.tab === tab));
  // Jede Ansicht bekommt ein frisches Element: verspätete Antworten einer vorigen Ansicht landen im Leeren.
  const mine = document.createElement("main");
  mine.id = "view";
  mine.setAttribute("aria-live", "polite");
  $current.replaceWith(mine);
  $current = mine;
  try {
    if (!parts.length) await viewSearch(params);
    else if (parts[0] === "loc") await viewLocation(parts[1] ? Number(parts[1]) : null);
    else if (parts[0] === "locitems") await viewLocationItems(Number(parts[1]));
    else if (parts[0] === "item" && parts[2] === "edit") await viewEdit(Number(parts[1]), params);
    else if (parts[0] === "item") await viewItem(Number(parts[1]));
    else if (parts[0] === "new") await viewEdit(null, params);
    else if (parts[0] === "tags") await viewTags();
    else if (parts[0] === "scan") await viewScan();
    else if (parts[0] === "box") await viewBox(Number(parts[1]));
    else if (parts[0] === "labels") await viewLabels();
    else if (parts[0] === "data") await viewData();
    else if (parts[0] === "reminders") await viewReminders();
    else if (parts[0] === "archive") await viewArchive(params);
    else if (parts[0] === "code") await openCode(parts[1] || "");
    else location.hash = "#/";
  } catch (e) {
    if (mine.isConnected) mine.innerHTML = `<div class="empty">${esc(e.message)}</div>`;
    else return;
  }
  if (!parts.length) return;
  window.scrollTo(0, 0);
}

window.addEventListener("hashchange", route);
route();
