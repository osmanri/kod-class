/* InfoBilim · Mini App
   Работает внутри Telegram (общий прогресс с ботом через API)
   или в обычном браузере в демо-режиме (прогресс в localStorage). */
(() => {
"use strict";

const C = window.CONTENT;
let LANG = window.LANG || "ru";
const tr = window.tr || (x => x);
/* казахский: подмешиваем перевод курса (то, чего нет в переводе, остаётся по-русски) */
const C0 = window.CONTENT_KK ? structuredClone(C) : null;   // русский оригинал: к нему возвращаемся при смене языка на лету
function restoreContent(t, src) {
  for (const k of Object.keys(src)) {
    const v = src[k];
    if (v && typeof v === "object") { if (t[k] && typeof t[k] === "object") restoreContent(t[k], v); else t[k] = structuredClone(v); }
    else t[k] = v;
  }
}
function applyContentLang() {
  if (C0) restoreContent(C, C0);
  const K = window.CONTENT_KK; if (LANG !== "kk" || !K) return;
  C.tracks.forEach(t => {
    const kt = (K.tracks || {})[t.id];
    if (kt) { t.title = kt.title || t.title; t.subtitle = kt.subtitle || t.subtitle;
      (t.sections || []).forEach((sec, i) => { if (kt.sections && kt.sections[i]) sec.title = kt.sections[i]; }); }
    t.lessons.forEach(l => {
      const kl = (K.lessons || {})[l.id]; if (!kl) return;
      l.title = kl.title; l.theory = kl.theory; l.tip = kl.tip; if (kl.code) l.code = kl.code;
      l.quiz.forEach((q, i) => { const kq = kl.quiz[i]; if (!kq) return;
        q.q = kq.q; if (kq.code) q.code = kq.code; if (kq.explain) q.explain = kq.explain; if (kq.options && q.options) q.options = kq.options;
        if (kq.hint) q.hint = kq.hint; if (kq.answers) q.answers = kq.answers; });
    });
  });
  (K.glossary || []).forEach((g, i) => { if (C.glossary[i]) { C.glossary[i].term = g.term || C.glossary[i].term; C.glossary[i].desc = g.text || C.glossary[i].desc; } });
  Object.entries(K.achievements || {}).forEach(([code, v]) => { const a = C.achievements.find(x => x.code === code); if (a) { a.title = v.title; a.desc = v.desc; } });
  (K.ranks || []).forEach((n, i) => { if (C.ranks[i]) C.ranks[i].name = n; });
}
applyContentLang();
const tg = window.Telegram && window.Telegram.WebApp;
let ONLINE = !!(tg && tg.initData);
const API_BASE = ((window.KK_CONFIG || {}).api || "").replace(/\/$/, "");   // адрес сервера бота; пусто — тот же адрес
const $app = document.getElementById("app");

// ─────────────── индексы контента ───────────────
const TRACK = {}, LESSON = {}, LTRACK = {};
C.tracks.forEach(t => { TRACK[t.id] = t; t.lessons.forEach(l => { LESSON[l.id] = l; LTRACK[l.id] = t; }); });
const ACH = Object.fromEntries(C.achievements.map(a => [a.code, a]));
const trackForGrade = g => C.tracks.find(t => t.grades.includes(g)) || C.tracks[0];
const UBT_G = 12;                                         // «класс» ҰБТ — подготовка к тесту
const gradeText = g => g === UBT_G ? "ҰБТ" : `${g} класс`;
const gradesLabel = t => t.grades.length === 1 ? gradeText(t.grades[0]) : `${t.grades[0]}–${t.grades.at(-1)} класс`;

// ─────────────── утилиты ───────────────
const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const today = () => new Date().toISOString().slice(0, 10);
const sleep = ms => new Promise(r => setTimeout(r, ms));
const haptic = (type) => {
  try {
    if (!tg || !tg.HapticFeedback) return;
    if (type === "ok" || type === "error" || type === "warning")
      tg.HapticFeedback.notificationOccurred(type === "ok" ? "success" : type);
    else tg.HapticFeedback.impactOccurred(type || "light");
  } catch (e) {}
};
let timers = [];
const every = (fn, ms) => timers.push(setInterval(fn, ms));
const afterRender = [];
const after = fn => afterRender.push(fn);

// ─────────────── данные: сервер или демо ───────────────
let S = null; // состояние ученика

const api = {
  async call(path, body) {
    const r = await fetch(API_BASE + path, {
      method: body ? "POST" : "GET",
      headers: { "X-Init-Data": tg.initData, "Content-Type": "application/json" },
      body: body ? JSON.stringify(body) : undefined,
    });
    if (!r.ok) throw new Error("API " + r.status);
    return r.json();
  },
  async me() { return ONLINE ? api.call("/api/me") : demo.state(); },
  async grade(grade) { return ONLINE ? api.call("/api/grade", { grade }) : demo.grade(grade); },
  async result(p) { return ONLINE ? api.call("/api/result", p) : demo.result(p); },
  async review(p) { return ONLINE ? api.call("/api/review", p) : demo.review(p); },
  async askStream(p, onDelta) {
    if (!(tg && tg.initData)) return "🤖 Кодик живёт в приложении внутри Telegram. Открой Mini App из бота — и я помогу подсказкой!";
    const fail = st => st.includes("404") ? "🤖 Кодик ещё не подключён на сервере. Скажи учителю!"
      : st.includes("500") ? "🤖 Кодик ещё не настроен: учителю нужно добавить ключи в Vercel (BOT_TOKEN, GEMINI_API_KEY)."
      : st.includes("401") ? "🤖 Кодик работает только в приложении внутри Telegram. Открой его из бота!" : "📡 Нет связи с Кодиком. Попробуй чуть позже.";
    try {
      const r = await fetch(API_BASE + "/api/ask", { method: "POST", headers: { "X-Init-Data": tg.initData, "Content-Type": "application/json" },
        body: JSON.stringify({ ...p, stream: true, lang: LANG, grade: S && S.user ? S.user.grade : null }) });
      if (!r.ok) return fail("API " + r.status);
      if (!r.body || !(r.headers.get("content-type") || "").startsWith("text/plain")) return (await r.json()).answer;   // сервер бота: обычный JSON
      const rd = r.body.getReader(), dec = new TextDecoder(); let acc = "";
      for (;;) { const { done, value } = await rd.read(); if (done) break; acc += dec.decode(value, { stream: true }); onDelta(acc); }
      return acc.trim() || "Давай попробуем иначе — переформулируй вопрос 🙂";
    } catch (e) { return "📡 Нет связи с Кодиком. Попробуй чуть позже."; }
  },
  async similar(lid, qi) {
    if (!(tg && tg.initData)) return { error: "🤖 Задания от ИИ работают в приложении внутри Telegram." };
    try {
      const r = await fetch(API_BASE + "/api/ask", { method: "POST", headers: { "X-Init-Data": tg.initData, "Content-Type": "application/json" },
        body: JSON.stringify({ mode: "similar", lid, qi, lang: LANG, grade: S && S.user ? S.user.grade : null }) });
      if (!r.ok) return { error: "📡 Нет связи. Попробуй позже." };
      const d = await r.json();
      return d.task || d.error ? d : { error: "📡 Нет связи. Попробуй позже." };
    } catch (e) { return { error: "📡 Нет связи. Попробуй позже." }; }
  },
  async ask(p) {
    // из Telegram всегда идём на /api/ask: это либо сервер бота, либо функция на Vercel (api/ask.js)
    if (!(tg && tg.initData)) return { answer: "🤖 Кодик живёт в приложении внутри Telegram. Открой Mini App из бота — и я помогу подсказкой!" };
    try { return await api.call("/api/ask", { ...p, lang: LANG, grade: S && S.user ? S.user.grade : null }); }
    catch (e) {
      const st = String(e.message || "");
      if (st.includes("404")) return { answer: "🤖 Кодик ещё не подключён на сервере. Скажи учителю!" };
      if (st.includes("500")) return { answer: "🤖 Кодик ещё не настроен: учителю нужно добавить ключи в Vercel (BOT_TOKEN, GEMINI_API_KEY)." };
      if (st.includes("401")) return { answer: "🤖 Кодик работает только в приложении внутри Telegram. Открой его из бота!" };
      return { answer: "📡 Нет связи с Кодиком. Попробуй чуть позже." };
    }
  },
};

const demo = {
  load() {
    try { return JSON.parse(localStorage.getItem("kk_demo")) || this.mem || null; } catch (e) { return this.mem || null; }
  },
  save(d) {
    d.ts = Date.now(); this.mem = d;
    try { localStorage.setItem("kk_demo", JSON.stringify(d)); } catch (e) {}
    this.cloud(d);
  },
  // Прогресс хранится ещё и в Telegram Cloud Storage: он привязан к аккаунту и доступен с любого устройства (лимит 4096 символов на ключ)
  cloud(d) {
    const cs = tg && tg.CloudStorage; if (!cs) return;
    try {
      const c = { ...d, log: (d.log || []).slice(-20) };
      let j = JSON.stringify(c);
      if (j.length > 4000) { c.log = []; c.mistakes = (c.mistakes || []).slice(-60); j = JSON.stringify(c); }
      cs.setItem("kk_demo", j);
    } catch (e) {}
  },
  pull() {   // при запуске: если в облаке данные новее, чем на этом устройстве — берём их
    const cs = tg && tg.CloudStorage; if (!cs) return Promise.resolve();
    return new Promise(res => {
      const t = setTimeout(res, 2500);
      try {
        cs.getItem("kk_demo", (err, v) => {
          clearTimeout(t);
          try {
            const c = v ? JSON.parse(v) : null, l = this.load();
            if (c && (!l || (c.ts || 0) > (l.ts || 0))) { this.mem = c; try { localStorage.setItem("kk_demo", JSON.stringify(c)); } catch (e) {} }
            else if (l && (!c || (l.ts || 0) > (c.ts || 0))) this.cloud(l);
          } catch (e) {}
          res();
        });
      } catch (e) { clearTimeout(t); res(); }
    });
  },
  get() {
    return this.load() || { name: (tg && tg.initDataUnsafe && tg.initDataUnsafe.user && tg.initDataUnsafe.user.first_name) || "Гость",
      grade: null, stars: 0, streak: 0, lastDay: null, results: {}, mistakes: [], achievements: [], log: [] };
  },
  touch(d) {
    const t = today(), y = new Date(Date.now() - 864e5).toISOString().slice(0, 10);
    if (d.lastDay === t) return;
    d.streak = d.lastDay === y ? d.streak + 1 : 1; d.lastDay = t;
  },
  check(d, extra = []) {
    const passedN = Object.entries(d.results).filter(([, [b, t]]) => b >= t * C.passRatio);
    const passedSet = new Set(passedN.map(([lid]) => lid));
    const cond = {
      first_lesson: passedN.length >= 1, five_lessons: passedN.length >= 5, ten_lessons: passedN.length >= 10,
      perfect: Object.values(d.results).some(([b, t]) => b === t),
      track_done: C.tracks.some(t => t.lessons.every(l => passedSet.has(l.id))),
      streak3: d.streak >= 3, streak7: d.streak >= 7, stars25: d.stars >= 25, stars50: d.stars >= 50,
    };
    extra.forEach(c => cond[c] = true);
    const fresh = Object.keys(cond).filter(c => cond[c] && !d.achievements.includes(c));
    d.achievements.push(...fresh);
    return fresh;
  },
  state() {
    const d = this.get();
    const streak = d.lastDay && (d.lastDay === today() || d.lastDay === new Date(Date.now() - 864e5).toISOString().slice(0, 10)) ? d.streak : 0;
    const [rank, toNext] = rankFor(d.stars);
    const bots = [["Аня", 42], ["Тимур", 35], ["Маша", 27], ["Глеб", 19], ["Соня", 12], ["Артём", 7]];
    const top = [...bots.map(([name, stars], i) => ({ id: -i - 1, name, grade: d.grade || 5, stars })),
      { id: 0, name: d.name, grade: d.grade, stars: d.stars }].sort((a, b) => b.stars - a.stars);
    return { user: { id: 0, name: d.name, grade: d.grade, stars: d.stars, streak, rank, toNext },
      results: d.results, mistakes: d.mistakes, achievements: d.achievements, exams: {}, className: null,
      top, topWeek: top.map(r => ({ ...r, stars: Math.round(r.stars / 3) })) };
  },
  grade(g) { const d = this.get(); d.grade = g; this.save(d); return this.state(); },
  result({ lid, correct, total, wrong, right }) {
    const d = this.get();
    const prev = d.results[lid] ? d.results[lid][0] : 0;
    const gained = Math.max(0, correct - prev);
    d.results[lid] = [Math.max(prev, correct), total];
    d.stars += gained;
    wrong.forEach(qi => { if (!d.mistakes.some(([l, q]) => l === lid && q === qi)) d.mistakes.push([lid, qi]); });
    d.mistakes = d.mistakes.filter(([l, q]) => !(l === lid && right.includes(q)));
    this.touch(d);
    const fresh = this.check(d);
    this.save(d);
    return { gained, newAchievements: fresh, state: this.state() };
  },
  review({ right, wrong }) {
    const d = this.get();
    const key = ([l, q]) => l + ":" + q;
    const rightSet = new Set(right.map(key));
    d.mistakes = d.mistakes.filter(m => !rightSet.has(key(m)));
    wrong.forEach(m => { if (!d.mistakes.some(x => key(x) === key(m))) d.mistakes.push(m); });
    this.touch(d);
    const fresh = this.check(d, d.mistakes.length ? [] : ["review_clean"]);
    this.save(d);
    return { newAchievements: fresh, state: this.state() };
  },
};

function rankFor(stars) {
  let cur = C.ranks[0].name, next = null;
  for (const r of C.ranks) { if (stars >= r.need) cur = r.name; else { next = r.need - stars; break; } }
  return [cur, next];
}
const isPassed = lid => { const r = S.results[lid]; return !!r && r[0] >= r[1] * C.passRatio; };
const passedCount = t => t.lessons.filter(l => isPassed(l.id)).length;
const isUnlocked = lid => { const t = LTRACK[lid]; if (t.grades.includes(UBT_G)) return true;   // в ҰБТ темы открыты сразу
   const i = t.lessons.findIndex(l => l.id === lid); return i === 0 || isPassed(t.lessons[i - 1].id); };
const myTrack = () => trackForGrade(S.user.grade || 1);


/* Цвет курса + читаемый цвет текста на нём */
const BRAND = "#d97757";   // единый акцент приложения (терракота)
function setAccent() {
  const color = BRAND, r = document.documentElement.style;
  r.setProperty("--c", color);
  const n = parseInt(color.slice(1), 16), R = n >> 16, G = (n >> 8) & 255, B = n & 255;
  r.setProperty("--on-c", (R * 299 + G * 587 + B * 114) / 1000 > 150 ? "#141413" : "#ffffff");
}

// ─────────────── роутер ───────────────
let INSTANT = false;   // смена языка: перерисовать на месте без анимаций и мигания
const stack = [];
const NAV = [["home", "house", "Главная", "home-1", "brand"], ["tracks", "folders", "Курсы", "class-lesson", "blue"], ["progress", "trophy", "Прогресс"]];
function go(name, params = {}, replace = false) {
  if (replace) stack.pop();
  stack.push({ name, params });
  render(false);
}
function back() { if (stack.length > 1) { stack.pop(); render(true); } }
function navTo(name) {
  if (stack.at(-1).name === name) return;
  stack.length = 0; stack.push({ name: "home", params: {} });
  if (name !== "home") stack.push({ name, params: {} });
  render(false);
}
function render(isBack) {
  timers.forEach(clearInterval); timers = [];
  const { name, params } = stack.at(-1);
  const html = SCREENS[name](params);
  $app.innerHTML = `<div class="page ${isBack ? "back" : ""}">${html}</div>`;
  $app.classList.toggle("no-anim", INSTANT);
  if (!INSTANT) window.scrollTo({ top: 0 });
  if (tg && tg.BackButton) stack.length > 1 ? tg.BackButton.show() : tg.BackButton.hide();
  renderNav(name);
  afterRender.splice(0).forEach(fn => fn());
  enhance($app);
}

/* Animata · navigation — нижнее меню со скользящей «таблеткой» */
function renderNav(name) {
  let nav = document.querySelector(".nav");
  const idx = NAV.findIndex(n => n[0] === name);
  const show = idx >= 0 && S && S.user.grade;
  $app.classList.toggle("no-nav", !show);
  if (!show) { if (nav) nav.remove(); return; }
  if (!nav) {
    nav = document.createElement("nav"); nav.className = "nav";
    nav.innerHTML = `<span class="pill-ind"></span>` + NAV.map(([id, ic, label, pi, hue]) =>
      `<button data-nav="${id}" aria-label="${label}"><span>${picon(pi, 26, hue) || `<i class="li" data-i="${ic}"></i>`}</span>${label}</button>`).join("");
    document.body.appendChild(nav);
  }
  nav.querySelectorAll("button").forEach((b, i) => b.classList.toggle("on", i === idx));
  nav.querySelector(".pill-ind").style.transform = `translateX(${idx * 100}%)`;
}

// ─────────────── компоненты (по мотивам Animata) ───────────────

/* text/per-character-rise */
const rise = (text) => `<span class="rise">${[...tr(text)].map((ch, i) =>
  `<span style="--i:${i}">${ch === " " ? "&nbsp;" : esc(ch)}</span>`).join("")}</span>`;

/* text/soft-blur-in — по словам */
const blurIn = (text) => `<span class="blur-in">${tr(text).split(" ").map((w, i) =>
  `<span style="--i:${i}">${esc(w)}</span>`).join(" ")}</span>`;

/* text/metis-text — ссылка с «убегающим» подчёркиванием */
const metis = (text, attrs) => `<button class="metis" ${attrs}>${esc(text)}</button>`;

/* Карточка-«папка» с вкладкой и стрелкой (витрина Animata) */
const folder = (tab, body, attrs = "", cls = "") => `
  <button class="folder ${cls}" ${attrs}>
    <span class="folder-tab"><span class="dot"></span>${tab}</span>
    <span class="folder-arrow">${ARROW}</span>
    <span class="folder-body ${cls.includes("spot") ? "spot" : ""}">${body}</span>
  </button>`;
const ARROW = `<svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M3 11 11 3M5 3h6v6"/></svg>`;

/* card/github-card-skew — карточка-статистика */
const skew = (num, lbl, foot = "") => `<div class="skew"><span class="num">${num}</span><span class="lbl">${lbl}</span>${foot ? `<span class="foot">${foot}</span>` : ""}</div>`;

/* widget/progress — сегментный прогресс */
function seg(pct, label = "Прогресс") {
  return `<div class="seg-wrap"><div class="seg-head"><small>${esc(label)}</small><b>${Math.round(pct)}%</b></div>
    <div class="seg" data-pct="${Math.min(100, pct)}"></div></div>`;
}
/* Сегменты строим по реальной ширине: одинаковая толщина и шаг, без «дрожания» */
function buildSeg(el) {
  const n = Math.max(8, Math.floor((el.clientWidth + 4) / 9)); // 5px сегмент + 4px шаг
  const on = Math.round(n * el.dataset.pct / 100);
  el.innerHTML = Array.from({ length: n }, (_, i) => `<i class="${i < on ? "on" : ""}" style="--i:${i}"></i>`).join("");
}

/* card/code — скелет кода */
const codeCard = () => `<div class="code-card"><div class="ic">&lt;/&gt;</div><div class="ln"></div><div class="ln"></div><div class="ln"></div></div>`;

/* graphs/ring-chart */
function ring(pct, { size = 96, stroke = 10, label = "", sub = "", color = "var(--c)" } = {}) {
  const r = (size - stroke) / 2, c = 2 * Math.PI * r;
  return `<div class="ring" style="width:${size}px;height:${size}px">
    <svg width="${size}" height="${size}">
      <circle class="track" cx="${size / 2}" cy="${size / 2}" r="${r}" fill="none" stroke-width="${stroke}"/>
      <circle class="value" data-pct="${pct}" cx="${size / 2}" cy="${size / 2}" r="${r}" fill="none"
        stroke="${color}" stroke-width="${stroke}" stroke-dasharray="${c}" stroke-dashoffset="${c}"/>
    </svg>
    <div class="label"><b>${label}</b><small>${sub}</small></div></div>`;
}

const counter = (n) => `<span data-count="${n}">0</span>`;

/* минимализм: без сетки, метеоров и свечения */
const heroBg = () => "";

const CHECK = `<svg class="check-draw" viewBox="0 0 26 26" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><circle cx="13" cy="13" r="12"/><path d="m8 13.5 3.5 3.5L18.5 9.5"/></svg>`;

/* Подсветка Python-кода */
const PY_RE = /(#.*$)|("(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*')|\b(def|return|if|elif|else|for|while|in|import|from|and|or|not|True|False|None|break|continue)\b|\b(print|range|len|int|input|sum|max|min|sorted|round|str|list|dict)\b|\b(\d+(?:\.\d+)?)\b/gm;
const isPy = lid => LESSON[lid].lang === "python";
function highlight(code, lid) {
  if (!isPy(lid)) return esc(code);
  let out = "", last = 0;
  code.replace(PY_RE, (m, com, str, kw, fn, num, off) => {
    out += esc(code.slice(last, off));
    out += `<span class="tok-${com ? "c" : str ? "s" : kw ? "k" : fn ? "f" : "n"}">${esc(m)}</span>`;
    last = off + m.length;
    return m;
  });
  return out + esc(code.slice(last));
}
const codeWindow = (code, lid, typing = false) => `
  <div class="code-window">
    <div class="bar"><i style="background:#ff5f57"></i><i style="background:#febc2e"></i><i style="background:#28c840"></i>
      <span>${isPy(lid) ? "main.py" : "программа"}</span></div>
    <pre ${typing ? `data-type-code="${lid}"` : ""}>${typing ? "" : highlight(code, lid)}</pre>
  </div>`;

/* Видео-объяснение играет прямо в приложении и запускается само (youtube-nocookie) */
const ytSearch = l => "https://www.youtube.com/results?search_query=" + encodeURIComponent(l.title + " урок для школьников");
const VKK = window.VIDEOS_KK || {};
const vidLang = () => (store.get("kk_vlang") === "kk" || store.get("kk_vlang") === "ru") ? store.get("kk_vlang") : LANG;
const ytSearchKK = l => "https://www.youtube.com/results?search_query=" + encodeURIComponent(l.title + " қазақша видеосабақ");
const vidSwitch = l => `<div class="vid-lang" role="group" aria-label="Язык видео">
    <button class="${vidLang() === "ru" ? "on" : ""}" data-act="vidlang" data-v="ru" data-id="${l.id}">РУС</button>
    <button class="${vidLang() === "kk" ? "on" : ""}" data-act="vidlang" data-v="kk" data-id="${l.id}">ҚАЗ</button></div>`;
const videoCard = l => {
  const kk = vidLang() === "kk", vid = kk ? VKK[l.id] : l.video;
  const sw = vidSwitch(l);
  if (vid) return sw + `
  <div class="video-frame reveal"><iframe src="https://www.youtube-nocookie.com/embed/${vid}?autoplay=1&rel=0&playsinline=1&modestbranding=1"
    title="Видео-объяснение" referrerpolicy="strict-origin-when-cross-origin"
    allow="autoplay; encrypted-media; picture-in-picture; fullscreen" allowfullscreen></iframe></div>
  <a class="video-link" href="https://www.youtube.com/watch?v=${vid}" target="_blank" rel="noopener">Не открывается? Смотреть на YouTube ↗</a>`;
  return sw + `
  <a class="video-card reveal empty" href="${kk ? ytSearchKK(l) : ytSearch(l)}" target="_blank" rel="noopener">
    <div class="video-poster"><span class="play"><svg viewBox="0 0 24 24"><path d="M8 5v14l11-7z" fill="currentColor"/></svg></span>
      <b>${kk ? "Найти видео на казахском" : "Найти видео на YouTube"}</b><small>по теме «${esc(l.title)}»</small></div></a>`;
};

/* Оживление компонентов после рендера */
function enhance(root) {
  const rings = () => root.querySelectorAll(".ring .value").forEach(el => {
    const c = parseFloat(el.getAttribute("stroke-dasharray"));
    el.style.strokeDashoffset = c * (1 - Math.min(1, el.dataset.pct / 100));
  });
  if (INSTANT) rings(); else requestAnimationFrame(rings);
  root.querySelectorAll(".seg[data-pct]").forEach(buildSeg);
  root.querySelectorAll("[data-count]").forEach(el => countUp(el, +el.dataset.count));
  root.querySelectorAll("[data-ticker]").forEach(el => ticker(el, el.dataset.ticker));
  root.querySelectorAll("[data-typing]").forEach(el => typeText(el, el.dataset.typing));
  root.querySelectorAll("[data-type-code]").forEach(el => typeCode(el));
  root.querySelectorAll("[data-cycle]").forEach(el => cycleText(el, JSON.parse(el.dataset.cycle)));
  root.querySelectorAll("[data-igrid]").forEach(igrid);
  root.querySelectorAll(".spot").forEach(spotlight);
  root.querySelectorAll(".stagger > *").forEach((el, i) => el.style.setProperty("--i", i));
  root.querySelectorAll(".reveal > *").forEach((el, i) => el.style.setProperty("--i", i));
}

/* text/counter */
function countUp(el, target, dur = 1100) {
  if (INSTANT) { el.textContent = target; return; }
  const t0 = performance.now();
  const step = (now) => {
    const p = Math.min(1, (now - t0) / dur);
    el.textContent = Math.round(target * (1 - Math.pow(1 - p, 4)));
    if (p < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

/* text/ticker — барабаны цифр */
function ticker(el, value) {
  el.classList.add("ticker");
  el.innerHTML = [...String(value)].map((ch, i) => /\d/.test(ch)
    ? `<span class="reel" data-d="${ch}" style="transition-delay:${i * 0.16}s">${Array.from({ length: 20 }, (_, k) => `<span>${k % 10}</span>`).join("")}</span>`
    : `<span>${esc(ch)}</span>`).join("");
  const go = () => el.querySelectorAll(".reel").forEach(r => r.style.transform = `translateY(-${(10 + +r.dataset.d) * 1.15}em)`);
  if (INSTANT) { el.querySelectorAll(".reel").forEach(r => r.style.transition = "none"); go(); return; }
  requestAnimationFrame(() => requestAnimationFrame(go));
}

/* text/typing-text */
async function typeText(el, text) {
  text = tr(text);
  if (INSTANT) { el.classList.add("typing", "done"); el.textContent = text; return; }
  el.classList.add("typing"); el.textContent = "";
  for (const ch of text) { if (!el.isConnected) return; el.textContent += ch; await sleep(50); }
  await sleep(700); el.classList.add("done");
}

/* Код печатается, затем подсвечивается */
async function typeCode(el) {
  const lid = el.dataset.typeCode, code = LESSON[lid].code;
  const delay = Math.max(6, Math.min(26, 1300 / code.length));
  if (INSTANT) { el.classList.add("typing", "done"); el.innerHTML = highlight(code, lid); return; }
  el.classList.add("typing");
  for (let i = 0; i < code.length; i++) {
    if (!el.isConnected) return;
    el.textContent = code.slice(0, i + 1);
    await sleep(code[i] === "\n" ? delay * 3 : delay);
  }
  el.classList.add("done"); el.innerHTML = highlight(code, lid);
}

/* text/swap-text */
function cycleText(el, words) {
  words = words.map(tr);
  let i = 0;
  el.classList.add("cycle");
  el.innerHTML = `<span>${esc(words[0])}</span>`;
  if (words.length < 2) return;
  every(() => {
    const old = el.lastElementChild; old.classList.add("out");
    i = (i + 1) % words.length;
    el.insertAdjacentHTML("beforeend", `<span>${esc(words[i])}</span>`);
    setTimeout(() => old.remove(), 460);
  }, 2400);
}

/* background/interactive-grid */
function igrid(el) {
  const host = el.parentElement, size = 30;
  const cols = Math.ceil(host.clientWidth / size), rows = Math.ceil(host.clientHeight / size);
  el.style.gridTemplateColumns = `repeat(${cols}, ${size}px)`;
  el.style.gridAutoRows = `${size}px`;
  el.innerHTML = "<i></i>".repeat(cols * rows);
  const cells = el.children;
  const light = (i) => { const c = cells[i]; if (!c) return; c.classList.add("lit"); setTimeout(() => c.classList.remove("lit"), 90); };
  host.addEventListener("pointermove", (e) => {
    const r = host.getBoundingClientRect();
    light(Math.floor((e.clientY - r.top) / size) * cols + Math.floor((e.clientX - r.left) / size));
  });
  every(() => light((Math.random() * cells.length) | 0), 380); // «дыхание» сетки без касаний
}

/* card/spotlight */
function spotlight(el) {
  const target = el.closest(".folder") || el;
  const move = (e) => {
    const r = el.getBoundingClientRect();
    el.style.setProperty("--mx", e.clientX - r.left + "px");
    el.style.setProperty("--my", e.clientY - r.top + "px");
    el.classList.add("lit");
  };
  target.addEventListener("pointermove", move);
  target.addEventListener("pointerdown", move);
  target.addEventListener("pointerleave", () => el.classList.remove("lit"));
}

/* button/ripple */
document.addEventListener("pointerdown", (e) => {
  const b = e.target.closest(".btn, .option");
  if (!b) return;
  const r = b.getBoundingClientRect(), d = Math.max(r.width, r.height);
  const dot = document.createElement("span");
  dot.className = "ripple-dot";
  dot.style.cssText = `width:${d}px;height:${d}px;left:${e.clientX - r.left - d / 2}px;top:${e.clientY - r.top - d / 2}px`;
  b.appendChild(dot);
  setTimeout(() => dot.remove(), 650);
});

/* overlay/toast */
let TOAST_T = 0;
function toast(text, ms = 2200) {   // одно сообщение за раз: новое заменяет старое, а не копится стопкой
  let wrap = document.querySelector(".toast-wrap");
  if (!wrap) { wrap = document.createElement("div"); wrap.className = "toast-wrap"; document.body.appendChild(wrap); }
  clearTimeout(TOAST_T); wrap.innerHTML = "";
  const t = document.createElement("div");
  t.className = "toast"; t.innerHTML = text;
  wrap.appendChild(t);
  TOAST_T = setTimeout(() => { t.classList.add("out"); setTimeout(() => t.remove(), 400); }, ms);
}

/* Конфетти */
function confetti(n = 150) {
  return;   // конфетти убрано (минимализм)
  const cv = document.getElementById("confetti"), ctx = cv.getContext("2d");
  cv.width = innerWidth * devicePixelRatio; cv.height = innerHeight * devicePixelRatio;
  ctx.setTransform(devicePixelRatio, 0, 0, devicePixelRatio, 0, 0);
  const colors = ["#d97757", "#e3b341", "#5fb98e", "#7fb2f0", "#f5f4ee", getComputedStyle(document.documentElement).getPropertyValue("--c").trim()];
  const ps = Array.from({ length: n }, () => ({
    x: innerWidth / 2 + (Math.random() - .5) * 80, y: innerHeight * .35,
    vx: (Math.random() - .5) * 13, vy: -Math.random() * 13 - 4, s: Math.random() * 7 + 4,
    r: Math.random() * 6, vr: (Math.random() - .5) * .3, c: colors[(Math.random() * colors.length) | 0],
  }));
  const t0 = performance.now();
  (function frame(now) {
    ctx.clearRect(0, 0, innerWidth, innerHeight);
    ps.forEach(p => {
      p.vy += .32; p.vx *= .99; p.x += p.vx; p.y += p.vy; p.r += p.vr;
      ctx.save(); ctx.translate(p.x, p.y); ctx.rotate(p.r); ctx.fillStyle = p.c;
      ctx.fillRect(-p.s / 2, -p.s / 4, p.s, p.s / 2); ctx.restore();
    });
    if (now - t0 < 3200) requestAnimationFrame(frame); else ctx.clearRect(0, 0, innerWidth, innerHeight);
  })(t0);
}

/* overlay/modal — шторка с достижением */
async function showAchievements(codes) {
  for (const code of codes) {
    const a = ACH[code]; if (!a) continue;
    haptic("ok"); confetti(90);
    await new Promise(resolve => {
      const bd = document.createElement("div"); bd.className = "sheet-backdrop";
      const sh = document.createElement("div"); sh.className = "sheet";
      sh.innerHTML = `<div class="big-emoji">${em(a.emoji)}</div>
        <div class="muted" style="margin-top:6px;font-weight:700">Новое достижение</div>
        <h2 class="grad-text">${esc(a.title)}</h2>
        <p class="muted" style="margin:0 0 20px">${esc(a.desc)}</p>
        <button class="btn shine">Класс!</button>`;
      const close = () => { bd.remove(); sh.remove(); resolve(); };
      bd.onclick = close; sh.querySelector("button").onclick = close;
      document.body.append(bd, sh);
    });
  }
}

/* Иконки: линейный набор Lucide (MIT), рисуется маской и берёт цвет текста — одинаково на iOS, Android и ПК.
   Эмодзи в тексте автоматически заменяются на линейные иконки. */
const ICON = { fire: "flame", "medal-1": "medal", "medal-2": "medal", "medal-3": "medal", "sports-medal": "medal", "military-medal": "award", bulb: "lightbulb", glow: "sun", "pc-robot": "monitor", "check-mark": "check", "cross-mark": "x", check: "circle-check", chat: "bot", lock: "lock", moon: "moon", sun: "sun" };
const COLORED = {};   // все иконки линейные (цветные не используются)   // цветные акценты: огонь, звезда, кубок, ракета, галочка…
const cSrc = n => "data:image/svg+xml;charset=utf-8," + encodeURIComponent(COLORED[n] || "");
(() => { const st = document.createElement("style");
  st.textContent = Object.entries(window.ICONS || {}).map(([n, v]) =>
    `.li[data-i="${n}"]{--m:url("data:image/svg+xml,${encodeURIComponent(v)}")}`).join("\n");
  document.head.append(st); })();
/* Цветные «пухлые» иконки (Streamline Plump, CC BY 4.0): у каждой свой цвет, как наклейки */
const PAL = { orange: ["#ff9f1c", "#c25f00"], gold: ["#ffcf3a", "#c48a00"], blue: ["#5cb8ff", "#1466c7"],
  purple: ["#c49bff", "#7340d1"], green: ["#7bd34f", "#2f8a12"], brand: ["#f4a585", "#c0502b"] };
const FLAME = (size = 34) => `<svg class="picon flame" viewBox="0 0 48 48" width="${size}" height="${size}" aria-hidden="true"><path fill="#ff8a1f" d="M24 4c1 5 3 7 6 10 1-2 1-4 1-6 6 4 11 10 11 19 0 10-8 17-18 17S6 37 6 27c0-5 2-8 5-11 0 3 1 5 3 6 0-8 4-14 10-18z"/><path fill="#ffb347" d="M24 24c4 3 8 6 8 11 0 4-3 7-8 7s-8-3-8-7c0-5 4-8 8-11z"/></svg>`;
const picon = (name, size = 34, hue = "brand") => {
  const b = (window.PLUMP || {})[name]; if (!b) return "";
  const [l, d] = PAL[hue] || PAL.brand;
  return `<svg class="picon" viewBox="0 0 48 48" width="${size}" height="${size}" aria-hidden="true">${b.replaceAll("#8fbffa", l).replaceAll("#2859c5", d)}</svg>`;
};
/* Системных эмодзи (Microsoft/Apple/Google) на сайте нет: каждое заменяется цветной иконкой Plump
   (как в Duolingo), цветным квадратиком, значком клавиши или обычной стрелкой. Чего нет в наборе — убирается. */
const EM_KEEP = new Set("↗↘↖↙↔↕↩↪™©®‼⁉".split(""));            // обычные текстовые символы, не эмодзи
const EM_ARROW = { "➡": "→", "⬆": "↑", "⬇": "↓", "⬅": "←", "↗": "↗", "↘": "↘", "↖": "↖", "↙": "↙", "↔": "↔", "↕": "↕", "⤴": "↗", "⤵": "↘" };
const EM_SW = { "🟩": "#4cc15a", "🟦": "#3b82f6", "🟥": "#ef4444", "🟨": "#f5c518", "🟧": "#f59e0b", "🟪": "#a855f7", "🟫": "#92400e", "⬛": "#111", "⬜": "#fff", "⚫": "#111", "⚪": "#fff", "🔴": "#ef4444", "🔵": "#3b82f6", "🟢": "#4cc15a", "🟡": "#f5c518", "🟠": "#f59e0b", "🟣": "#a855f7", "⭕": "ring" };
const EM_X = new Set(["❌", "✖", "❎", "✘"]);
const EM_RE = /\p{Extended_Pictographic}(?:\ufe0f|\ufe0e|[\u{1F3FB}-\u{1F3FF}]|\u200d\p{Extended_Pictographic}\ufe0f?)*|[0-9#*]\ufe0f?\u20e3|[\u{1F1E6}-\u{1F1FF}]{2}/gu;
const emKey = e => e.replace(/[\ufe0f\ufe0e\u{1F3FB}-\u{1F3FF}]/gu, "");
const emPlump = k => { const m = (window.PLUMP_EM || {})[k]; if (!m || !(window.PLUMP || {})[m[0]]) return "";
  const [l, d] = PAL[m[1]] || PAL.brand;
  return `<svg class="picon pem" viewBox="0 0 48 48" aria-hidden="true">${window.PLUMP[m[0]].replaceAll("#8fbffa", l).replaceAll("#2859c5", d)}</svg>`; };
const SVG_X = `<svg class="picon pem" viewBox="0 0 48 48" aria-hidden="true"><circle cx="24" cy="24" r="19" fill="#ff8a8a" stroke="#c0392b" stroke-width="4"/><path d="m16.5 16.5 15 15m0-15-15 15" stroke="#c0392b" stroke-width="5" stroke-linecap="round"/></svg>`;
/* html для одного эмодзи; inline=true — внутри текста (цветные квадраты вместо «иконки-урока») */
function emHtml(e, inline) {
  const k = emKey(e);
  if (k === "🔥") return FLAME(34).replace('class="picon flame"', 'class="picon pem flame"');
  if (/^[0-9#*]\u20e3$/.test(k)) return `<span class="kc">${k[0]}</span>`;
  if (EM_X.has(k)) return SVG_X;
  if (inline && EM_SW[k]) return EM_SW[k] === "ring" ? `<i class="sw ring"></i>` : `<i class="sw" style="--sw:${EM_SW[k]}"></i>`;
  const p = emPlump(k); if (p) return p;
  if (EM_SW[k]) return EM_SW[k] === "ring" ? `<i class="sw ring"></i>` : `<i class="sw" style="--sw:${EM_SW[k]}"></i>`;
  if (EM_ARROW[k]) return EM_ARROW[k];
  return "";                                                  // нет иконки — не показываем системный смайл
}
const em = e => emHtml(e, false);
const ico = (name, size = 40, cls = "") => (window.PLUMP_UI || {})[name] ? picon(window.PLUMP_UI[name][0], size, window.PLUMP_UI[name][1]) : COLORED[name]
  ? `<img class="aico cim ${cls}" src="${cSrc(name)}" width="${size}" height="${size}" alt="" draggable="false">`
  : `<i class="li aico ${cls}" data-i="${ICON[name] || name}" style="width:${size}px;height:${size}px" aria-hidden="true"></i>`;
document.addEventListener("click", e => {
  const i = e.target.closest(".aico") || (e.target.closest("button,.skew") || {}).querySelector?.(".aico");
  if (i) { i.classList.remove("boing"); void i.offsetWidth; i.classList.add("boing"); }
});
function emojify(root) {
  if (!root || root.nodeType === 8) return;
  const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
    acceptNode: n => !n.parentNode || /SCRIPT|STYLE|TEXTAREA|INPUT/.test(n.parentNode.nodeName) ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT });
  const nodes = []; while (w.nextNode()) nodes.push(w.currentNode);
  nodes.forEach(n => {
    const t = n.nodeValue;
    EM_RE.lastIndex = 0;
    if (!EM_RE.test(t)) return;
    EM_RE.lastIndex = 0;
    let out = "", last = 0, m, changed = false;
    while ((m = EM_RE.exec(t))) {
      const seq = m[0], k = emKey(seq);
      if (EM_KEEP.has(seq) || (/^[\u2190-\u21ff\u27a1\u2b05-\u2b07]$/.test(seq) && !EM_ARROW[k])) continue;   // текстовая стрелка
      let h = emHtml(seq, true), end = m.index + seq.length;
      if (!h && t[end] === " " && (m.index === 0 || t[m.index - 1] === " " || t[m.index - 1] === "\n")) end++;   // убрали смайл — убираем и пробел после него
      out += esc(t.slice(last, m.index)) + h; last = end; changed = true;
    }
    if (!changed) return;
    out += esc(t.slice(last));
    if (!/<(svg|span|i)\b/.test(out)) { n.nodeValue = out.replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&amp;/g, "&"); return; }
    const tpl = document.createElement("template"); tpl.innerHTML = out; n.replaceWith(tpl.content);
  });
}
new MutationObserver(ms => ms.forEach(m => m.addedNodes.forEach(n => {
  if (n.nodeType === 1 && !n.classList.contains("pem") && !n.classList.contains("kc")) emojify(n); else if (n.nodeType === 3 && n.parentNode) emojify(n.parentNode);
}))).observe(document.body, { childList: true, subtree: true });
const LOGO_OLD = `<svg class="logo" viewBox="0 0 40 40" fill="none"><rect x="2" y="2" width="36" height="36" rx="11" fill="var(--c)"/>
  <path class="l-a" d="m16 14-6 6 6 6" stroke="var(--on-c)" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>
  <path class="l-b" d="m24 14 6 6-6 6" stroke="var(--on-c)" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>
  <rect class="l-cur" x="19" y="12" width="2.6" height="16" rx="1.3" fill="var(--on-c)"/></svg>`;
const THEME_ICON = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
  <g class="sun"><circle cx="12" cy="12" r="4.2"/><path class="rays" d="M12 2.5v2.2M12 19.3v2.2M2.5 12h2.2M19.3 12h2.2M5.3 5.3l1.6 1.6M17.1 17.1l1.6 1.6M5.3 18.7l1.6-1.6M17.1 6.9l1.6-1.6"/></g>
  <path class="moon" d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z"/></svg>`;
/* ── помощник «Кодик» (Gemini через сервер; верный ответ знает только сервер) ── */
const KODIK = ico("chat", 34, "kodik-ico");
const kodikFab = (lid, qi = "") => `<button class="kodik-fab" data-act="kodik" data-lid="${lid}" data-qi="${qi}" aria-label="Спросить Кодика">${KODIK}<span>Спросить Кодика</span></button>`;
let CHAT = { lid: null, qi: null, hist: [] };
function renderChat() {
  const box = document.querySelector(".kodik-msgs"); if (!box) return;
  box.innerHTML = "";
  CHAT.hist.forEach(m => {
    const d = document.createElement("div"); d.className = "kmsg " + (m.role === "user" ? "me" : "bot");
    fillMsg(d, m.text);
    if (m.img) { const im = new Image(); im.src = m.img; im.className = "kmsg-img"; im.alt = ""; d.prepend(im); }
    box.append(d);
  });
  box.scrollTop = box.scrollHeight;
}
function fillMsg(d, text) {
  d.textContent = "";
  text.split("```").forEach((part, i) => {
    if (i % 2) { const pre = document.createElement("pre"); pre.textContent = part.replace(/^\w*\n/, ""); d.append(pre); }
    else if (part.trim()) { const p = document.createElement("p");
      part.trim().split("`").forEach((t, j) => { if (j % 2) { const c = document.createElement("code"); c.textContent = t; p.append(c); } else p.append(t); });
      d.append(p); }
  });
}
// фото решения: уменьшаем на телефоне до ~1280 px и JPEG, чтобы запрос был лёгким (≈150–300 КБ)
function shrinkPhoto(file, max = 1280) {
  return new Promise((ok, bad) => {
    const url = URL.createObjectURL(file), im = new Image();
    im.onload = () => {
      const k = Math.min(1, max / Math.max(im.naturalWidth, im.naturalHeight));
      const c = document.createElement("canvas"); c.width = Math.round(im.naturalWidth * k); c.height = Math.round(im.naturalHeight * k);
      const x = c.getContext("2d"); x.fillStyle = "#fff"; x.fillRect(0, 0, c.width, c.height); x.drawImage(im, 0, 0, c.width, c.height);
      URL.revokeObjectURL(url); ok(c.toDataURL("image/jpeg", 0.82));
    };
    im.onerror = () => { URL.revokeObjectURL(url); bad(new Error("img")); };
    im.src = url;
  });
}
let CHAT_BUSY = false;
async function sendChat(text, img = null) {
  if (CHAT_BUSY || (!text.trim() && !img)) return;
  CHAT_BUSY = true;
  if (img && !text.trim()) text = tr("Проверь моё решение на фото");
  const history = CHAT.hist.slice(-8).map(m => ({ role: m.role, text: m.img ? "[фото] " + m.text : m.text }));
  CHAT.hist.push({ role: "user", text, img }); renderChat();
  const box = document.querySelector(".kodik-msgs");
  const typing = document.createElement("div"); typing.className = "kmsg bot typing"; typing.innerHTML = "<i></i><i></i><i></i>"; box.append(typing); box.scrollTop = box.scrollHeight;
  let live = null;   // пузырь, в который по мере прихода дописывается ответ
  const p = { text, lid: CHAT.lid, qi: CHAT.qi === "" ? null : +CHAT.qi, history };
  if (img) p.image = { mime: "image/jpeg", data: img.split(",")[1] };
  const answer = await api.askStream(p, acc => {
    if (!live) { typing.remove(); live = document.createElement("div"); live.className = "kmsg bot"; box.append(live); }
    fillMsg(live, acc); box.scrollTop = box.scrollHeight;
  });
  CHAT.hist.push({ role: "model", text: answer }); renderChat();
  CHAT_BUSY = false;
}
function openKodik(lid, qi) {
  if (CHAT.lid !== lid || CHAT.qi !== qi) CHAT = { lid, qi, hist: [] };
  if (!CHAT.hist.length) CHAT.hist.push({ role: "model", text: tr("Привет! Я Кодик 🤖 Спроси что-нибудь по уроке — помогу подсказкой, но готовый ответ не скажу: ты справишься сам 💪") + "\n\n" + tr("📷 Реши в тетради и пришли фото — я найду, где ошибка, и подскажу.") });
  const wrap = document.createElement("div"); wrap.className = "kodik-wrap";
  wrap.innerHTML = `<div class="sheet-backdrop show" data-close></div><div class="kodik-sheet">
    <div class="kodik-head">${KODIK}<div class="grow"><b>Кодик</b><small class="muted">помощник по уроку «${esc(LESSON[lid].title)}»</small></div><button class="back-btn" data-close aria-label="Закрыть">✕</button></div>
    <div class="kodik-msgs"></div>
    <form class="kodik-form"><label class="kodik-cam" aria-label="Фото решения" title="Фото решения">${ico("camera", 24)}<input type="file" accept="image/*" hidden></label><input class="kodik-text" maxlength="300" placeholder="Задай вопрос…" autocomplete="off"><button class="btn" type="submit">➤</button></form></div>`;
  document.body.append(wrap);
  wrap.addEventListener("click", e => { if (e.target.closest("[data-close]")) wrap.remove(); });
  const ti = wrap.querySelector(".kodik-text");
  wrap.querySelector("form").addEventListener("submit", e => {
    e.preventDefault(); const v = ti.value; ti.value = ""; sendChat(v);
  });
  wrap.querySelector("input[type=file]").addEventListener("change", async e => {
    const f = e.target.files && e.target.files[0]; e.target.value = "";
    if (!f) return;
    try { const img = await shrinkPhoto(f); const v = ti.value; ti.value = ""; haptic(); sendChat(v, img); }
    catch (err) { toast("Не получилось открыть фото 🙈"); }
  });
  renderChat(); setTimeout(() => ti.focus(), 250);
}

const brandbar = () => `<div class="brandbar"><span class="brand"><svg class="brand-logo" viewBox="0 0 512 512" aria-hidden="true"><rect width="512" height="512" rx="116" fill="#d97757"/>  <g transform="translate(0 20)" fill="none" stroke="#f5f4ee" stroke-width="22" stroke-linecap="round" stroke-linejoin="round">    <!-- открытая книга -->    <path d="M256 188 C216 160 164 156 112 170 V344 C164 330 216 334 256 362 C296 334 348 330 400 344 V170 C348 156 296 160 256 188 Z"/>    <path d="M256 188 V362"/>    <!-- код-скобки на страницах -->    <path d="M206 232 L172 262 L206 292"/>    <path d="M306 232 L340 262 L306 292"/>  </g>  <!-- искра знания над книгой -->  <circle cx="256" cy="132" r="18" fill="#161514"/></svg><span class="brand-name">InfoBilim</span></span>
  <button class="lang-toggle ${LANG}" data-act="lang" role="switch" aria-checked="${LANG === "kk"}" aria-label="Язык / Тіл"><i class="lt-knob"></i><span class="lt-kk">ҚАЗ</span><span class="lt-ru">РУС</span></button>
  <button class="theme-toggle" data-act="theme" aria-label="Сменить тему" aria-pressed="${isLight()}">${ico(isLight() ? "sun" : "moon", 30)}</button></div>`;

const BACK_ICO = `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 14 4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11"/></svg>`;
const CLOSE_ICO = `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M6 6l12 12M18 6 6 18"/></svg>`;
const topbar = (title, sub = "", icon = BACK_ICO) => `<div class="topbar"><div class="grow">${sub ? `<small class="muted">${sub}</small>` : ""}<h2>${title}</h2></div>
  <button class="back-btn" data-act="back" aria-label="Назад">${icon === "✕" ? CLOSE_ICO : icon}</button></div>`;

// ─────────────── экраны ───────────────
const SCREENS = {};

SCREENS.loading = () => `
  <div class="skeleton" style="height:230px;border-radius:26px"></div>
  <div class="grid2" style="margin-top:14px">${'<div class="skeleton" style="height:120px"></div>'.repeat(4)}</div>
  <div style="max-width:220px;margin:26px auto 0">${codeCard()}</div>`;

SCREENS.grade = () => `
  ${stack.length > 1 ? topbar("Сменить класс") : ""}
  <div class="center" style="margin:22px 0 24px">
    <div style="max-width:200px;margin:0 auto 18px">${codeCard()}</div>
    <h1 style="font-size:32px">${blurIn("В каком ты классе?")}</h1>
    <p class="muted" style="margin:8px 0 0">Подберу курс программирования под твой возраст</p>
  </div>
  <div class="grades stagger">${Array.from({ length: 12 }, (_, i) => {
    const g = i + 1, t = trackForGrade(g), ubt = g === UBT_G;
    return `<button class="grade-tile ${ubt ? "ubt" : ""}" style="--tc:${t.color}" data-act="grade" data-g="${g}">
      <span class="e">${em(t.emoji)}</span><b>${ubt ? "ҰБТ" : g}</b><small>${ubt ? "подготовка" : "класс"}</small><span class="bar"></span></button>`;
  }).join("")}</div>
  <div class="panel reveal" style="margin-top:18px">
    ${C.tracks.map(t => `<div class="row" style="margin:7px 0"><span style="font-size:20px">${em(t.emoji)}</span>
      <span class="grow"><b>${gradesLabel(t)}</b> <span class="muted">· ${esc(t.title)}</span></span></div>`).join("")}
  </div>`;

SCREENS.home = () => {
  const t = myTrack(); setAccent(t.color);
  const done = passedCount(t), total = t.lessons.length;
  const next = t.lessons.find(l => !isPassed(l.id));
  const lessonsDone = Object.keys(S.results).filter(isPassed).length;
  const words = t.lessons.map(l => l.title.toLowerCase());
  const badges = S.achievements.map(c => ACH[c]).filter(Boolean);
  const marquee = [...badges.map(a => `<span>${em(a.emoji)} ${esc(a.title)}</span>`),
    ...C.achievements.filter(a => !S.achievements.includes(a.code)).map(a => `<span class="off">🔒 ${esc(a.title)}</span>`)].join("");
  return `${brandbar()}
  <section class="hero">
    ${heroBg()}
    <div class="content">
      <span class="chip"><span class="dot"></span>${gradeText(S.user.grade)}</span>
      <h1><span data-typing="Привет, ${esc(S.user.name.split(" ")[0])}!"></span></h1>
      <p>Сегодня учим: <b style="color:var(--text)" data-cycle='${esc(JSON.stringify(words))}'></b></p>
      <div class="stats stagger">
        ${skew(counter(S.user.stars), "звёзд собрано", `${ico("star", 16)} за ответы`)}
        ${skew(`${FLAME(34)}${counter(S.user.streak)}`, "дней подряд", "серия")}
        ${skew(counter(lessonsDone), "уроков пройдено", "✅ всего")}
      </div>
    </div>
  </section>

  <div class="section"><h3>Продолжить</h3>${metis("Все уроки ↗", `data-act="openTrack" data-id="${t.id}"`)}</div>
  <div class="panel trail spot">
    <div class="row">
      ${ring(total ? done / total * 100 : 0, { size: 84, stroke: 9, label: `${done}/${total}`, sub: "уроков" })}
      <div class="grow">
        <small class="muted">${em(t.emoji)} ${esc(t.title)} · ${gradesLabel(t)}</small>
        <div style="font:600 19px/1.25 var(--serif);margin:3px 0 4px">${next ? esc(next.title) : "Курс пройден!"}</div>
        <small class="shimmer-text">${esc(S.user.rank)}${S.user.toNext ? ` · ещё ${S.user.toNext} ⭐ до нового звания` : ""}</small>
      </div>
    </div>
    <div style="margin-top:14px">${seg(total ? done / total * 100 : 0, "Прогресс курса")}</div>
    <button class="btn shine" style="margin-top:14px" data-act="${next ? "openLesson" : "openTrack"}" data-id="${next ? next.id : t.id}">
      ${next ? "Продолжить урок" : "Открыть курс"}</button>
  </div>

  <div class="section"><h3>Разделы</h3></div>
  <div class="grid2 static-grid">
    ${folder("Ошибки", `${S.mistakes.length ? `<span class="badge-count">${S.mistakes.length}</span>` : ""}<span class="tile-ico">${picon("synchronize", 36, "orange")}</span>
      <span class="tile-title">Повторение</span><span class="tile-sub">${S.mistakes.length ? "есть что исправить" : "всё чисто ✨"}</span>`, `data-go="review"`, "spot")}
    ${folder("Значки", `<span class="tile-ico">${picon("star-medal", 36, "gold")}</span><span class="tile-title">${S.achievements.length} из ${C.achievements.length}</span>
      <span class="tile-sub">собирай коллекцию</span>`, `data-go="progress"`, "spot")}
    ${folder("Справочник", `<span class="tile-ico">${picon("book-1", 36, "blue")}</span><span class="tile-title">${C.glossary.length} терминов</span>
      <span class="tile-sub">карточки-перевёртыши</span>`, `data-go="glossary"`, "spot")}
    ${folder("Класс", `<span class="tile-ico">${picon("graduation-cap", 36, "purple")}</span><span class="tile-title">${gradeText(S.user.grade)}</span>
      <span class="tile-sub">сменить курс</span>`, `data-go="grade"`, "spot")}
  </div>

  <div class="section"><h3>Значки</h3><small class="muted">${badges.length} из ${C.achievements.length}</small></div>
  <div class="marquee"><div class="marquee-track">${marquee}${marquee}</div></div>
  ${ONLINE ? "" : `<p class="muted center" style="font-size:12.5px;margin-top:22px">Прогресс хранится на этом устройстве. Общий прогресс появится, когда приложение подключено к серверу бота.</p>`}
  <p class="muted center" style="font-size:11px;margin-top:10px;opacity:.7"><span>Иконки:</span> <a href="https://github.com/webalys-hq/streamline-vectors" target="_blank" rel="noopener" style="color:inherit">Streamline</a> (CC BY 4.0)</p>`;
};

SCREENS.tracks = () => `
  <div class="topbar"><div class="grow"><small class="muted">1–11 класс</small><h2>Все курсы</h2></div></div>
  <div class="stagger">${C.tracks.map(t => {
    const d = passedCount(t), n = t.lessons.length, mine = t.id === myTrack().id;
    return `<div style="--c:${t.color};margin-bottom:14px">${folder(gradesLabel(t) + (mine ? " · твой" : ""), `
      <span class="track-row"><span class="track-emoji" style="--tc:${t.color}">${em(t.emoji)}</span>
        <span class="grow"><span class="tile-title" style="margin:0">${esc(t.title)}</span><span class="tile-sub">${esc(t.subtitle)}</span></span></span>
      <div style="margin-top:12px">${seg(d / n * 100, `${d} из ${n} уроков`)}</div>`, `data-act="openTrack" data-id="${t.id}"`, "spot")}</div>`;
  }).join("")}</div>`;

SCREENS.track = ({ id }) => {
  const t = TRACK[id]; setAccent(t.color);
  const firstOpen = t.lessons.find(l => !isPassed(l.id));
  const d = passedCount(t);
  return `${topbar(esc(t.title), `${em(t.emoji)} ${gradesLabel(t)}`)}
  <section class="hero">
    ${heroBg()}
    <div class="content">
      <span class="chip"><span class="dot"></span>${t.subject} · ${t.lessons.length} уроков</span>
      <h1 style="font-size:24px">${blurIn(t.subtitle)}</h1>
      <div style="margin-top:14px">${seg(d / t.lessons.length * 100, `Пройдено ${d} из ${t.lessons.length}`)}</div>
    </div>
  </section>
  <div class="path stagger">${t.lessons.map((l, i) => {
    const sec = t.sections && t.sections.find(x => x.ids[0] === l.id);
    const r = S.results[l.id], passed = isPassed(l.id), open = isUnlocked(l.id);
    const cls = passed ? (r[0] === r[1] ? "perfect" : "done") : !open ? "locked" : l === firstOpen ? "current" : "";
    return `${sec ? `<div class="path-section"><span>${esc(sec.title)}</span></div>` : ""}<div class="node-wrap" style="--k:${Math.sin(i * 1.25).toFixed(2)}">
      ${l === firstOpen && open ? `<span class="node-tag">СТАРТ</span>` : ""}
      <button class="node ${cls}" data-act="openLesson" data-id="${l.id}" aria-label="${esc(l.title)}">${!open ? ico("lock", 40) : em(l.emoji)}</button>
      <div class="node-label">${i + 1}. ${esc(l.title)}
        ${r ? `<div class="node-stars">${"⭐".repeat(r[0])}${"☆".repeat(r[1] - r[0])}</div>` : ""}</div>
    </div>`;
  }).join("")}</div>`;
};

SCREENS.lesson = ({ id, step = 0 }) => {
  const l = LESSON[id], t = LTRACK[id]; setAccent(t.color);
  const idx = t.lessons.indexOf(l) + 1;
  const head = topbar(esc(l.title), `${em(t.emoji)} Урок ${idx} · ${["Теория", "Пример", "Практика"][step]}`) +
    `<div class="steps">${[0, 1, 2].map(s => `<i class="${s <= step ? "on" : ""}"></i>`).join("")}</div>`;
  if (step === 0) {
    const blocks = l.theory.split("\n\n").map(b => `<p style="margin:0 0 12px">${b.replace(/\n/g, "<br>")}</p>`).join("");
    return head + `${videoCard(l)}
      <div class="panel lesson-text reveal"><div style="font-size:34px;margin-bottom:6px">${em(l.emoji)}</div>${blocks}</div>
      <div class="sticky-bottom"><button class="btn shine" data-act="step" data-id="${id}" data-step="1">Понятно, дальше</button></div>`;
  }
  return head + `${codeWindow(l.code, id, true)}
    <div class="tip reveal"><div>💡 ${esc(l.tip)}</div></div>
    ${pzOf(id) ? `<button class="panel pz-entry" data-act="openPz" data-id="${id}">${ico("puzzle", 30)}<div class="grow"><b>Собери код из блоков</b><br><small class="muted">Без печати: расставь строки по порядку</small></div>${pzDone().includes(id) ? ico("check", 26) : `<span class="pz-go">›</span>`}</button>` : ""}
    <div class="panel" style="margin-top:12px"><div class="row"><span style="font-size:26px">🧠</span>
      <div class="grow"><b>Дальше — ${l.quiz.length} задания</b><br><small class="muted">Ответ с первой попытки — ⭐. Ошибёшься — дам подсказку.</small></div></div></div>
    <div class="sticky-bottom"><button class="btn shine" data-act="startQuiz" data-id="${id}">К практике</button></div>`;
};

// ─────────────── движок заданий ───────────────
let Q = null;
function fisher(a) { for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; } return a; }

function startSession(mode, items, lid) {
  Q = { mode, items, lid, pos: 0, correct: 0, tries: 0, excluded: [], revealed: false, wrong: [], right: [], feedback: null };
  go("quiz", {}, stack.at(-1).name === "quiz");
}

SCREENS.quiz = () => {
  if (!Q) return SCREENS.home();
  const [lid, qi] = Q.items[Q.pos], l = LESSON[lid], q = l.quiz[qi], t = LTRACK[lid];
  setAccent(t.color);
  const n = Q.items.length;
  let body;
  if (q.input) {
    body = `<input class="answer-input" id="ans" inputmode="text" autocomplete="off" placeholder="Твой ответ" ${Q.revealed ? "disabled" : ""}>
      ${Q.revealed ? "" : `<button class="btn" style="margin-top:12px" data-act="checkInput">Проверить</button>`}`;
  } else {
    const perm = (Q.perms = Q.perms || {})[Q.pos] = (Q.perms || {})[Q.pos] || fisher(q.options.map((_, i) => i));
    body = `<div class="options stagger">${perm.map((i, k) => { const o = q.options[i];
      let cls = "";
      if (Q.revealed && i === q.answer) cls = "right";
      else if (Q.revealed && i === Q.lastPick) cls = "wrong";
      else if (Q.excluded.includes(i)) cls = "gone";
      return `<button class="option ${cls}" data-act="pick" data-i="${i}" ${Q.revealed ? "disabled" : ""}>
        <span class="letter">${cls === "right" ? ico("check-mark", 18) : cls === "wrong" ? ico("cross-mark", 18) : "ABCD"[k]}</span><span>${esc(o)}</span></button>`;
    }).join("")}</div>`;
  }
  const fb = Q.feedback ? `<div class="feedback ${Q.feedback.kind}">${Q.feedback.html}</div>` : "";
  const bottom = Q.revealed
    ? `<div class="sticky-bottom"><button class="btn shine" data-act="next">${Q.pos + 1 >= n ? "Итоги" : "Дальше"}</button></div>`
    : `<button class="btn ghost" style="margin-top:14px" data-act="skip">Не знаю — покажи ответ</button>`;
  const sub = Q.mode === "lesson" ? `${em(t.emoji)} ${esc(l.title)}` : `🔁 Работа над ошибками · ${esc(l.title)}`;
  return `${topbar(`Задание ${Q.pos + 1} из ${n}`, sub, "✕")}
    ${seg(Q.pos / n * 100, "Практика")}
    <div class="q-title">${esc(q.q)}</div>
    ${q.code ? `<div style="margin-bottom:14px">${codeWindow(q.code, lid)}</div>` : ""}
    ${Q.revealed ? "" : kodikFab(lid, qi)}
    ${body}${fb}${simCard()}${bottom}`;
};

/* «Ещё одно задание»: после ошибки ИИ придумывает похожую задачу. Это тренировка — на звёзды и прогресс не влияет. */
function simCard() {
  if (!Q.revealed || !Q.missed) return "";
  const m = Q.sim;
  if (!m) return `<button class="btn ghost sim-btn" data-act="simTask">${ico("sparkles", 22)} Ещё одно такое задание</button>`;
  if (m.loading) return `<div class="panel sim"><div class="sim-head">🎯 Придумываю похожее задание…</div><div class="skeleton" style="height:18px;margin:10px 0"></div><div class="skeleton" style="height:46px;margin-top:8px"></div><div class="skeleton" style="height:46px;margin-top:8px"></div></div>`;
  if (m.error) return `<div class="panel sim"><div class="sim-head">${esc(m.error)}</div><button class="btn ghost" style="margin-top:10px" data-act="simTask">Попробовать ещё раз</button></div>`;
  const t = m.task, done = m.pick != null;
  const opts = t.options.map((o, i) => {
    const cls = done && i === t.answer ? "right" : done && i === m.pick ? "wrong" : "";
    return `<button class="option ${cls}" data-act="simPick" data-i="${i}" ${done ? "disabled" : ""}>
      <span class="letter">${cls === "right" ? ico("check-mark", 18) : cls === "wrong" ? ico("cross-mark", 18) : "ABCD"[i]}</span><span>${esc(o)}</span></button>`;
  }).join("");
  const res = !done ? "" : m.pick === t.answer
    ? `<div class="feedback ok"><div class="fb-head">${ico("check", 34)}Теперь получилось! 💪</div>${esc(t.explain)}</div>`
    : `<div class="feedback no"><div class="fb-head">✕ Пока не то</div>Правильный ответ: <b>${esc(t.options[t.answer])}</b><br><span class="muted">${esc(t.explain)}</span></div>`;
  return `<div class="panel sim"><div class="sim-head">🎯 Тренировка <small class="muted">· не влияет на звёзды · придумал ИИ, может ошибаться</small></div>
    <div class="q-title sim-q">${esc(t.q)}</div>
    ${t.code ? `<div style="margin-bottom:12px">${codeWindow(t.code, Q.items[Q.pos][0])}</div>` : ""}
    <div class="options">${opts}</div>${res}
    ${done ? `<button class="btn ghost" style="margin-top:12px" data-act="simTask">${ico("sparkles", 22)} Ещё одно</button>` : ""}</div>`;
}
function rerenderSim() {
  render(false);
  document.querySelector(".page").style.animation = "none";
  document.querySelectorAll(".stagger > *, .seg i").forEach(e => { e.style.animation = "none"; e.style.opacity = 1; });
  const c = document.querySelector(".sim .feedback") || document.querySelector(".sim");
  if (c) c.scrollIntoView({ behavior: "smooth", block: "center" });
}

/* ─────────────── «Собери код»: Python из готовых строк (печатать на телефоне не нужно) ─────────────── */
const PZ_DATA = window.PARSONS || {};
const pzOf = id => PZ_DATA[id] && (PZ_DATA[id][LANG] || PZ_DATA[id].ru);
const pzDone = () => { try { return JSON.parse(store.get("kk_pz") || "[]"); } catch (e) { return []; } };
let PZ = null;
function pzStart(id) {
  const p = pzOf(id), all = [...p.lines, ...p.extra].map((_, i) => i);
  let pool; do { pool = [...all].sort(() => Math.random() - .5); } while (pool.length > 2 && pool.every((v, i) => v === i));
  PZ = { id, p, placed: [], pool, checks: 0, bad: -1, done: false };
}
const pzLine = (i, extra = "") => {
  const s = PZ.p.lines.concat(PZ.p.extra)[i], ind = (s.length - s.trimStart().length) / 4;
  return `<button class="pz-block ${extra}" data-act="pzTap" data-b="${i}" style="--ind:${ind}">${ind ? `<span class="pz-ind">${"<i></i>".repeat(ind)}</span>` : ""}<code>${highlight(s.trimStart(), PZ.id)}</code></button>`;
};
function pzPrefix() {   // сколько первых строк уже стоят верно (по лучшему из допустимых порядков)
  let best = 0, seq = PZ.p.accept[0];
  for (const a of PZ.p.accept) { let k = 0; while (k < PZ.placed.length && PZ.placed[k] === a[k]) k++; if (k > best) { best = k; seq = a; } }
  return { best, seq };
}
function pzRunHtml() {
  const p = PZ.p, tr_ = p.trace, n = tr_.length, k = Math.min(PZ.step, n - 1), ev = tr_[k], prev = k > 0 ? tr_[k - 1] : null;
  const last = k === n - 1;
  const rows = p.lines.map((s, i) => {
    const ind = (s.length - s.trimStart().length) / 4;
    return `<div class="pz-rrow ${ev.i === i ? "cur" : ""}" data-i="${i}"><span class="pz-n">${i + 1}</span><div class="pz-rline" style="--ind:${ind}">${ind ? `<span class="pz-ind">${"<i></i>".repeat(ind)}</span>` : ""}<code>${highlight(s.trimStart(), PZ.id)}</code></div></div>`;
  }).join("");
  const vars = Object.entries(ev.vars || {});
  const chips = vars.length ? vars.map(([name, v]) => `<span class="pz-var ${prev && (prev.vars || {})[name] !== v ? "chg" : ""}"><b>${esc(name)}</b> = ${esc(v)}</span>`).join("")
    : `<small class="muted">Пока нет переменных</small>`;
  const outTxt = ev.out.replace(/\n$/, "");
  const explain = p.lines.map((s, i) => `<div class="pz-exrow ${ev.i === i ? "cur" : ""}"><code>${highlight(s.trim(), PZ.id)}</code><span>${esc(p.ex[i])}</span></div>`).join("");
  return `<div class="pz-label">Запуск программы <small class="muted">· <span>Шаг ${k + 1} из ${n}</span></small></div>
    <div class="code-window pz-prog pz-run"><div class="bar"><i style="background:#ff5f57"></i><i style="background:#febc2e"></i><i style="background:#28c840"></i><span>main.py</span></div>${rows}</div>
    <div class="pz-say"><div class="pz-say-t">${ev.depth ? `<span class="pz-depth">Вызов функции · уровень ${ev.depth}</span>` : ""}${esc(p.ex[ev.i])}</div></div>
    <div class="pz-vars">${chips}</div>
    <div class="pz-label" style="margin-top:12px">Вывод программы</div>
    <pre class="pz-out pz-term">${outTxt ? esc(outTxt) : `<span class="pz-dim">пока пусто</span>`}</pre>
    <div class="pz-ctrl">
      <button class="btn ghost" data-act="pzRestart" aria-label="Сначала">${SVG_REDO}</button>
      <button class="btn ghost" data-act="pzStep" data-d="-1" ${k === 0 ? "disabled" : ""} aria-label="Назад">‹</button>
      <button class="btn pz-play" data-act="pzPlay">${PZ.playing ? SVG_PAUSE + "Пауза" : last ? SVG_REDO + "Ещё раз" : SVG_PLAY + "Дальше"}</button>
      <button class="btn ghost" data-act="pzStep" data-d="1" ${last ? "disabled" : ""} aria-label="Вперёд">›</button>
    </div>
    ${last ? `<div class="feedback ok"><div class="fb-head">${ico("check", 34)}Готово! Программа выполнена</div>Python прошёл по строкам сверху вниз и вывел то, что ты видишь выше.</div>` : ""}
    <div class="pz-label">Разбор по блокам</div>
    <div class="panel pz-explain">${explain}</div>`;
}
function pzBoard() {
  const p = PZ.p, need = p.lines.length;
  if (PZ.done) return `${pzRunHtml()}<div class="sticky-bottom"><button class="btn shine" data-act="pzNext">${LESSON[PZ.id].quiz.length ? "К практике" : "Готово"}</button></div>`;
  const prog = PZ.placed.map((b, k) => `<div class="pz-row"><span class="pz-n">${k + 1}</span>${pzLine(b, PZ.bad >= 0 && k >= PZ.bad ? "bad" : "")}</div>`).join("")
    + Array.from({ length: Math.max(0, need - PZ.placed.length) }, (_, k) => `<div class="pz-row"><span class="pz-n">${PZ.placed.length + k + 1}</span><div class="pz-slot"></div></div>`).join("");
  const pool = PZ.pool.filter(b => !PZ.placed.includes(b));
  const res = `${PZ.bad >= 0 ? `<div class="feedback hint"><div class="fb-head">${ico("sparkles", 30)}Почти!</div><span>${PZ.bad === 0 ? "Подумай, с какой строки программа должна начаться." : `Первые ${PZ.bad} стр. верно, а с выделенной что-то не так.`}</span>${p.extra.length ? " <span>Одна строка здесь лишняя — она с ошибкой.</span>" : ""}</div>` : ""}
       <div class="pz-actions"><button class="btn ghost" data-act="pzReset">Сбросить</button>
       ${PZ.checks >= 2 ? `<button class="btn ghost" data-act="pzHint">Подсказка</button>` : ""}
       <button class="btn pz-runbtn" data-act="pzCheck" ${PZ.placed.length === need ? "" : "disabled"}>${SVG_PLAY}Запустить</button></div>`;
  return `<div class="pz-label">Твоя программа <small class="muted">· нажми на строку, чтобы убрать</small></div>
    <div class="code-window pz-prog"><div class="bar"><i style="background:#ff5f57"></i><i style="background:#febc2e"></i><i style="background:#28c840"></i><span>main.py</span></div>${prog}</div>
    <div class="pz-label">Строки кода <small class="muted">· <span>нажимай по порядку</span>${p.extra.length ? " · <span>одна лишняя</span>" : ""}</small></div><div class="pz-pool">${pool.map(b => pzLine(b)).join("") || `<small class="muted">Все строки на месте — нажми «Запустить»</small>`}</div>
    ${res}`;
}
function pzRedraw() { const b = document.querySelector(".pz-board"); if (b) b.innerHTML = pzBoard(); }
const SVG_PLAY = `<svg class="pz-svg" viewBox="0 0 24 24" aria-hidden="true"><path d="M7 4.8v14.4a1 1 0 0 0 1.5.86l12-7.2a1 1 0 0 0 0-1.72l-12-7.2A1 1 0 0 0 7 4.8z" fill="currentColor"/></svg>`;
const SVG_PAUSE = `<svg class="pz-svg" viewBox="0 0 24 24" aria-hidden="true"><rect x="5.5" y="4" width="4.5" height="16" rx="1.4" fill="currentColor"/><rect x="14" y="4" width="4.5" height="16" rx="1.4" fill="currentColor"/></svg>`;
const SVG_REDO = `<svg class="pz-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 12a8 8 0 1 0 2.6-5.9"/><path d="M4 4v5h5"/></svg>`;
function pzStop() { if (PZ) PZ.playing = false; clearInterval(PZ_TIMER); PZ_TIMER = 0; }
let PZ_TIMER = 0;
function pzTick() {
  if (!PZ || !PZ.done || !document.querySelector(".pz-run")) { pzStop(); return; }
  PZ.step++;
  if (PZ.step >= PZ.p.trace.length - 1) pzStop();
  pzRunRedraw();
}
function pzRunRedraw() {   // перерисовать запуск, не сдвигая страницу
  const y = window.scrollY, b = document.querySelector(".pz-board"); if (!b) return;
  b.innerHTML = pzBoard(); window.scrollTo(0, y);
}
function pzPlay() {
  pzStop(); PZ.playing = true; pzRunRedraw(); PZ_TIMER = setInterval(pzTick, 1500);
}
SCREENS.parsons = ({ id }) => {
  const l = LESSON[id], t = LTRACK[id]; setAccent(t.color);
  if (!PZ || PZ.id !== id) pzStart(id);
  return `${topbar("Собери код", `🧩 ${esc(l.title)}`)}
    <div class="panel pz-goal"><div class="pz-label" style="margin-top:0">Программа должна вывести:</div><pre class="pz-out">${esc(PZ.p.output)}</pre></div>
    <div class="pz-board">${pzBoard()}</div>`;
};

function answer(correct, pick = null, skipped = false) {
  if (!Q || Q.revealed) return;
  const [lid, qi] = Q.items[Q.pos], q = LESSON[lid].quiz[qi];
  if (!correct && !skipped && Q.tries === 0) {
    Q.tries = 1; haptic("warning");
    if (pick !== null) Q.excluded.push(pick);
    Q.fbMake = () => ({ kind: "hint", html: `<div class="fb-head">💡 Почти! Попробуй ещё раз</div>${esc(q.hint || "Перечитай теорию урока — ответ там 😉")}` });
    Q.feedback = Q.fbMake();
    return rerenderQuiz(true);
  }
  Q.revealed = true; Q.lastPick = pick; Q.missed = !correct;
  const firstTry = correct && Q.tries === 0;
  if (firstTry) Q.correct++;
  (correct ? Q.right : Q.wrong).push([lid, qi]);
  const right = q.input ? q.answers[0] : q.options[q.answer];
  const praise = ["Верно!", "Отлично!", "Супер!", "В точку!", "Так держать!"][Math.floor(Math.random() * 5)];
  if (correct) {
    haptic("ok"); if (firstTry) toast("+1 ⭐", 1200);
    Q.fbMake = () => ({ kind: "ok", html: `<div class="fb-head">${ico("check", 34)}${praise}${firstTry ? "" : " <small class='muted' style='font:600 13px var(--sans)'>со второй попытки</small>"}</div>${esc(q.explain)}` });
  } else {
    haptic("error");
    Q.fbMake = () => ({ kind: "no", html: `<div class="fb-head">${skipped ? "📘 Разберёмся" : "✕ Ошибка"}</div>
      Правильный ответ: <b>${esc(right)}</b><br><span class="muted">${esc(q.explain)}</span>
      ${skipped ? "" : `<br><small class="muted">Задание попадёт в «Работу над ошибками».</small>`}` });
  }
  Q.feedback = Q.fbMake();
  rerenderQuiz(false);
}

function rerenderQuiz(wrongShake) {
  const keep = document.getElementById("ans") ? document.getElementById("ans").value : "";
  render(false);
  document.querySelector(".page").style.animation = "none";
  document.querySelectorAll(".stagger > *, .seg i").forEach(e => { e.style.animation = "none"; e.style.opacity = 1; });
  const inp = document.getElementById("ans");
  if (inp) {
    inp.value = Q.revealed ? keep : "";
    if (wrongShake) inp.classList.add("wrong");
    if (!Q.revealed) inp.focus();
  }
  const fb = document.querySelector(".feedback");
  if (fb) fb.scrollIntoView({ behavior: "smooth", block: "center" });
}

const norm = s => s.trim().replace(/^["'«»]+|["'«»]+$/g, "").toLowerCase().replace(/,/g, ".").replace(/\s+/g, " ");

async function finishQuiz() {
  const q = Q; Q = null;
  go("loadingResult", {}, true);
  let res;
  try {
    res = q.mode === "lesson"
      ? await api.result({ lid: q.lid, correct: q.correct, total: q.items.length, wrong: q.wrong.map(x => x[1]), right: q.right.map(x => x[1]) })
      : await api.review({ right: q.right, wrong: q.wrong });
  } catch (e) {
    toast("😕 Нет связи с сервером. Попробуй ещё раз.");
    stack.length = 0; return go("home");
  }
  S = res.state;
  go("result", { q, gained: res.gained || 0, ach: res.newAchievements || [] }, true);
}

SCREENS.loadingResult = () => `<div style="max-width:240px;margin:110px auto 0">${codeCard()}</div>
  <p class="muted center" style="margin-top:18px">Считаем звёзды…</p>`;

SCREENS.result = ({ q, gained, ach }) => {
  const total = q.items.length, pct = Math.round(q.correct / total * 100);
  const ok = q.mode === "review" || q.correct >= total * C.passRatio;
  const perfect = q.correct === total;
  after(() => { if (ok) { confetti(perfect ? 200 : 120); haptic("ok"); } setTimeout(() => showAchievements(ach), 1400); });
  if (q.mode === "review") {
    return `<div class="center" style="margin-top:34px">
      ${ring(pct, { size: 150, stroke: 13, label: `${q.correct}/${total}`, sub: "с первой попытки" })}
      <h1 style="margin:18px 0 6px;font-size:30px">${rise(S.mistakes.length ? "Хорошая работа!" : "Ошибок не осталось!")}</h1>
      <p class="muted">${S.mistakes.length ? `Осталось на повторение: ${S.mistakes.length}` : "Ты молодец 🧹✨"}</p></div>
      ${S.mistakes.length ? `<button class="btn shine" style="margin-top:12px" data-act="review">Продолжить</button>` : ""}
      <button class="btn ghost" style="margin-top:10px" data-act="home">В главное меню</button>`;
  }
  const t = LTRACK[q.lid], i = t.lessons.findIndex(l => l.id === q.lid), next = t.lessons[i + 1];
  return `<div class="center" style="margin-top:26px">
    <div class="res-ico res-emoji">${perfect ? "🏆" : ok ? "🎉" : "💪"}</div>
    ${ring(pct, { size: 160, stroke: 14, label: `${q.correct}/${total}`, sub: "с 1-й попытки", color: ok ? "var(--c)" : "var(--bad)" })}
    <h1 style="margin:18px 0 6px;font-size:30px">${rise(perfect ? "Идеально!" : ok ? "Урок пройден!" : "Почти получилось")}</h1>
    <p class="muted" style="margin:0 0 16px">${ok ? (next ? "🔓 Открыт следующий урок" : "🎓 Курс пройден! Контрольная ждёт в боте") : "Реши с первой попытки хотя бы половину. Повтори теорию — получится 💪"}</p>
    </div>
    <div class="grid2">${skew(`+<span data-ticker="${gained}"></span> ${ico("star", 30)}`, "новые звёзды")}${skew(`<span data-ticker="${S.user.stars}"></span>`, "всего звёзд", esc(S.user.rank))}</div>
    <div style="margin-top:18px">
      ${ok && next ? `<button class="btn shine" data-act="openLesson" data-id="${next.id}">Следующий урок</button>`
        : !ok ? `<button class="btn shine" data-act="openLesson" data-id="${q.lid}">Повторить теорию</button>` : ""}
      <div class="grid2" style="margin-top:8px">
        <button class="btn ghost" data-act="startQuiz" data-id="${q.lid}">Ещё раз</button>
        <button class="btn ghost" data-act="openTrack" data-id="${t.id}">К курсу</button>
      </div>
      <button class="btn ghost" style="margin-top:8px" data-act="home">В главное меню</button></div>`;
};

SCREENS.review = () => {
  setAccent(myTrack().color);
  if (!S.mistakes.length) return `${topbar("Работа над ошибками")}
    <div class="panel center" style="padding:40px 20px"><div style="font-size:60px">✨</div>
      <h2 style="margin:10px 0 6px">${blurIn("Ошибок нет!")}</h2><p class="muted">Все задания решены верно. Так держать!</p></div>`;
  const groups = {};
  S.mistakes.forEach(([lid]) => groups[lid] = (groups[lid] || 0) + 1);
  return `${topbar("Работа над ошибками", "как в ЯКласс")}
    <div class="panel trail center"><div style="font-size:44px">🔁</div>
      <h2 style="margin:6px 0">${counter(S.mistakes.length)} на повторение</h2>
      <p class="muted" style="margin:0 0 16px">Ошибки возвращаются, пока не решишь их верно</p>
      <button class="btn shine" data-act="review">Начать (до 5 заданий)</button></div>
    <div class="section"><h3>По темам</h3></div>
    <div class="stagger">${Object.entries(groups).map(([lid, n]) => `<div class="panel row">
      <span style="font-size:24px">${em(LESSON[lid].emoji)}</span><span class="grow"><b>${esc(LESSON[lid].title)}</b><br>
      <small class="muted">${em(LTRACK[lid].emoji)} ${esc(LTRACK[lid].title)}</small></span><b>${n}</b></div>`).join("")}</div>`;
};

SCREENS.progress = () => {
  setAccent(myTrack().color);
  const all = C.tracks.reduce((a, t) => a + t.lessons.length, 0);
  const passed = Object.keys(S.results).filter(isPassed).length;
  const nextRank = C.ranks.find(r => r.need > S.user.stars);
  const prevNeed = [...C.ranks].reverse().find(r => r.need <= S.user.stars).need;
  const rankPct = nextRank ? (S.user.stars - prevNeed) / (nextRank.need - prevNeed) * 100 : 100;
  return `<div class="topbar"><div class="grow"><small class="muted">${esc(S.user.name)}</small><h2>Мой прогресс</h2></div></div>
    <section class="hero">${heroBg()}
      <div class="content">
        <div class="row">${ring(passed / all * 100, { size: 96, stroke: 10, label: `${passed}`, sub: "уроков" })}
          <div class="grow"><span class="chip"><span class="dot"></span>${esc(S.user.rank)}</span>
            <h1 style="font-size:36px;margin:8px 0 2px"><span data-ticker="${S.user.stars}"></span> <span class="grad-text">звёзд</span></h1>
            <p style="font-size:13px">${nextRank ? `До «${esc(nextRank.name)}» — ${S.user.toNext} ⭐` : "Максимальное звание! 🚀"}</p></div></div>
        <div style="margin-top:14px">${seg(rankPct, "До следующего звания")}</div>
        <div class="stats stagger">
          ${skew(`${FLAME(34)}${counter(S.user.streak)}`, "дней подряд")}
          ${skew(counter(Object.values(S.results).filter(([b, t]) => b === t).length), "без ошибок")}
          ${skew(counter(S.mistakes.length), "на повторении")}
        </div>
      </div>
    </section>
    <div class="section"><h3>Значки</h3><small class="muted">${S.achievements.length} из ${C.achievements.length}</small></div>
    <div class="badges stagger">${C.achievements.map(a => {
      const got = S.achievements.includes(a.code);
      return `<button class="badge ${got ? "got" : "locked"}" data-act="badgeInfo" data-code="${a.code}"><span class="e">${em(a.emoji)}</span><b>${esc(a.title)}</b></button>`;
    }).join("")}</div>
    <div class="section"><h3>Курсы</h3></div>
    <div class="stagger">${C.tracks.map(t => { const d = passedCount(t); return `<div class="panel" style="--c:${t.color}">
      <div class="row" style="margin-bottom:10px"><span style="font-size:22px">${em(t.emoji)}</span><b class="grow">${esc(t.title)}</b><small class="muted">${gradesLabel(t)}</small></div>
      ${seg(d / t.lessons.length * 100, `${d} из ${t.lessons.length} уроков`)}</div>`; }).join("")}</div>`;
};

SCREENS.glossary = () => `${topbar("Справочник", "нажми на карточку, чтобы перевернуть")}
  <div class="grid2 stagger">${C.glossary.map(g => `
    <button class="flip" data-act="flip"><span class="flip-inner" style="display:block">
      <span class="flip-face flip-front">${esc(g.term)}</span>
      <span class="flip-face flip-back">${esc(g.desc)}</span></span></button>`).join("")}</div>`;

/* смена языка на лету: без перезагрузки, анимаций и мигания */
function setLang(l) {
  if (l === LANG) return;
  const old = LANG, y = window.scrollY;
  store.set("kk_lang", l); LANG = l; window.LANG = l; document.documentElement.lang = l;
  applyContentLang();
  if (S && S.user && !ONLINE) S.user.rank = rankFor(S.user.stars)[0];
  document.querySelector(".nav")?.remove();                 // нижнее меню пересоздастся на новом языке
  document.querySelector(".kodik-wrap")?.remove(); CHAT = { lid: null, qi: null, hist: [] }; CHAT_BUSY = false;
  pzStop(); PZ = null;
  if (Q && Q.fbMake) Q.feedback = Q.fbMake();
  INSTANT = true; try { render(false); } finally { INSTANT = false; }
  window.scrollTo(0, y);
  const t = document.querySelector(".lang-toggle");          // бегунок плавно переезжает
  if (t) { t.classList.replace(l, old); requestAnimationFrame(() => requestAnimationFrame(() => { t.classList.replace(old, l); t.setAttribute("aria-checked", l === "kk"); })); }
}

// ─────────────── действия ───────────────
const ACTIONS = {
  back,
  home: () => { stack.length = 0; go("home"); },
  async grade(el) {
    haptic("medium");
    S = await api.grade(+el.dataset.g);
    stack.length = 0; go("home");
  },
  kodik(el) { openKodik(el.dataset.lid, el.dataset.qi); },
  vidlang(el) { store.set("kk_vlang", el.dataset.v); go("lesson", { id: el.dataset.id, step: 0 }, true); },
  lang() { setLang(LANG === "kk" ? "ru" : "kk"); },
  theme() {
    store.set("kk_theme", isLight() ? "dark" : "light");
    document.documentElement.classList.add("theme-anim");
    applyTheme(); setTimeout(() => document.documentElement.classList.remove("theme-anim"), 500);
    tg && tg.HapticFeedback && tg.HapticFeedback.selectionChanged();
  },
  playVideo(el) {
    el.innerHTML = `<iframe src="https://www.youtube-nocookie.com/embed/${el.dataset.vid}?rel=0&autoplay=1&playsinline=1" title="Видео-объяснение"
      allow="autoplay; encrypted-media; picture-in-picture; fullscreen" allowfullscreen loading="lazy"></iframe>`;
    el.removeAttribute("data-act"); el.classList.add("playing");
  },
  openTrack: el => go("track", { id: el.dataset.id }),
  openLesson(el) {
    const id = el.dataset.id;
    if (!isUnlocked(id)) { haptic("error"); return toast("🔒 Сначала пройди предыдущий урок"); }
    haptic(); go("lesson", { id, step: 0 });
  },
  step: el => go("lesson", { id: el.dataset.id, step: +el.dataset.step }, true),
  startQuiz(el) { const id = el.dataset.id; startSession("lesson", LESSON[id].quiz.map((_, i) => [id, i]), id); },
  review() {
    if (!S.mistakes.length) return toast("Ошибок нет 🎉");
    startSession("review", [...S.mistakes].sort(() => Math.random() - .5).slice(0, 5), null);
  },
  pick(el) { const i = +el.dataset.i, [lid, qi] = Q.items[Q.pos]; answer(i === LESSON[lid].quiz[qi].answer, i); },
  checkInput() {
    const inp = document.getElementById("ans");
    if (!inp.value.trim()) return inp.focus();
    const [lid, qi] = Q.items[Q.pos], q = LESSON[lid].quiz[qi];
    answer(q.answers.map(norm).includes(norm(inp.value)), null);
  },
  skip: () => answer(false, null, true),
  openPz(el) { haptic(); pzStop(); PZ = null; go("parsons", { id: el.dataset.id }); },
  pzTap(el) {
    if (!PZ || PZ.done) return;
    const b = +el.dataset.b, k = PZ.placed.indexOf(b);
    if (k >= 0) PZ.placed.splice(k, 1); else PZ.placed.push(b);
    PZ.bad = -1; tg && tg.HapticFeedback && tg.HapticFeedback.selectionChanged(); pzRedraw();
  },
  pzReset() { PZ.placed = []; PZ.bad = -1; haptic(); pzRedraw(); },
  pzCheck() {
    if (!PZ || PZ.placed.length !== PZ.p.lines.length) return;
    PZ.checks++;
    const { best } = pzPrefix();
    if (best === PZ.placed.length) {
      PZ.done = true; PZ.step = 0; haptic("ok"); confetti(70);
      const d = pzDone(); if (!d.includes(PZ.id)) { d.push(PZ.id); store.set("kk_pz", JSON.stringify(d)); }
    } else { PZ.bad = best; haptic("error"); }
    pzRedraw();
    if (PZ.done) { window.scrollTo({ top: 0, behavior: "smooth" }); if (PZ.p.trace) pzPlay(); }
    else { const f = document.querySelector(".pz-board .feedback"); if (f) f.scrollIntoView({ behavior: "smooth", block: "center" }); }
  },
  pzPlay() {
    if (!PZ || !PZ.done) return;
    if (PZ.playing) { pzStop(); pzRunRedraw(); return; }
    if (PZ.step >= PZ.p.trace.length - 1) PZ.step = 0;
    haptic(); pzPlay();
  },
  pzStep(el) { if (!PZ || !PZ.done) return; pzStop(); PZ.step = Math.max(0, Math.min(PZ.p.trace.length - 1, PZ.step + +el.dataset.d)); haptic(); pzRunRedraw(); },
  pzRestart() { if (!PZ || !PZ.done) return; PZ.step = 0; haptic(); pzPlay(); },
  pzHint() {   // ставит следующую верную строку (лишнее после верного начала убирается)
    const { best, seq } = pzPrefix();
    PZ.placed = PZ.placed.slice(0, best); if (best < seq.length) PZ.placed.push(seq[best]);
    PZ.bad = -1; haptic(); pzRedraw();
  },
  pzNext() { const id = PZ.id; pzStop(); PZ = null; if (LESSON[id].quiz.length) startSession("lesson", LESSON[id].quiz.map((_, i) => [id, i]), id); else back(); },
  async simTask() {
    if (!Q || (Q.sim && Q.sim.loading)) return;
    haptic(); const pos = Q.pos, [lid, qi] = Q.items[pos];
    Q.sim = { loading: true }; rerenderSim();
    const d = await api.similar(lid, qi);
    if (!Q || Q.pos !== pos) return;
    Q.sim = d.task ? { task: d.task, pick: null } : { error: d.error }; rerenderSim();
  },
  simPick(el) {
    const m = Q && Q.sim; if (!m || !m.task || m.pick != null) return;
    m.pick = +el.dataset.i; haptic(m.pick === m.task.answer ? "ok" : "error"); rerenderSim();
  },
  next() {
    Q.pos++; Q.tries = 0; Q.excluded = []; Q.revealed = false; Q.feedback = null; Q.lastPick = null; Q.missed = false; Q.sim = null;
    if (Q.pos >= Q.items.length) return finishQuiz();
    go("quiz", {}, true);
  },
  flip: el => { el.classList.toggle("on"); haptic(); },
  badgeInfo(el) { const a = ACH[el.dataset.code]; toast(`${em(a.emoji)} <b>${esc(a.title)}</b> — ${esc(a.desc)}`, 2600); },
};

document.addEventListener("click", (e) => {
  const a = e.target.closest("[data-act]");
  if (a) { e.preventDefault(); return ACTIONS[a.dataset.act](a); }
  const n = e.target.closest("[data-nav]");
  if (n) { haptic(); return navTo(n.dataset.nav); }
  const g = e.target.closest("[data-go]");
  if (g) { haptic(); go(g.dataset.go); }
});
document.addEventListener("keydown", (e) => { if (e.key === "Enter" && e.target.id === "ans") ACTIONS.checkInput(); });

// ─────────────── темы ───────────────
const store = { get: k => { try { return localStorage.getItem(k); } catch (e) { return null; } },
                set: (k, v) => { try { localStorage.setItem(k, v); } catch (e) {} } };
function isLight() {
  const m = store.get("kk_theme");
  if (m === "light" || m === "dark") return m === "light";
  return tg && tg.colorScheme ? tg.colorScheme === "light" : matchMedia("(prefers-color-scheme: light)").matches;
}
function applyTheme() {
  const light = isLight();
  document.documentElement.classList.toggle("light", light);
  const bg = light ? "#f5f4ee" : "#161514";
  if (tg) try { tg.setHeaderColor(bg); tg.setBackgroundColor(bg); } catch (e) {}
  document.querySelectorAll(".theme-toggle").forEach(b => { b.setAttribute("aria-pressed", light); b.innerHTML = ico(light ? "sun" : "moon", 30); });
}

// ─────────────── старт ───────────────
async function boot() {
  applyTheme();
  if (tg) { tg.ready(); tg.expand(); tg.BackButton.onClick(back); }
  setAccent("#d97757");
  go("loading");
  if (ONLINE) {   // нет сервера бота (например, статичный хостинг) — работаем локально, как в демо
    try {
      const r = await fetch(API_BASE + "/api/ping", { signal: AbortSignal.timeout(4000) });
      const j = r.ok ? await r.json() : null;
      if (!j || !j.ok) ONLINE = false;
    } catch (e) { ONLINE = false; }
  }
  if (!ONLINE) await demo.pull();
  try { S = await api.me(); } catch (e) {
    $app.innerHTML = `<div class="panel center" style="margin-top:40px"><div style="font-size:48px">😕</div>
      <h2>Не удалось загрузить</h2><p class="muted">Проверьте интернет и откройте приложение ещё раз.</p></div>`;
    return;
  }
  stack.length = 0;
  go(S.user.grade ? "home" : "grade");
}
boot();
})();
