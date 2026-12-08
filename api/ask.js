/* Кодик для Mini App на Vercel (то же, что assistant.py в боте).
   Переменные окружения (Vercel → Settings → Environment Variables):
     GEMINI_API_KEY   — ключ Google AI Studio (обязательно)
     BOT_TOKEN        — токен бота: нужен, чтобы проверять, что запрос пришёл из Telegram (обязательно)
     GEMINI_MODEL, GEMINI_FALLBACK_MODEL, AI_DAILY_LIMIT, AI_DAILY_BUDGET — по желанию */
const crypto = require("crypto");
const DATA = require("./_data.json");   // системный промпт и уроки; обновляется командой python tools/export_prompt.py

const MODEL = process.env.GEMINI_MODEL || "gemini-3.5-flash-lite";
// gemini-3.5-flash на бесплатном тарифе даёт всего ~20 запросов в сутки, поэтому запасными стоят другие lite-модели
const FALLBACK = process.env.GEMINI_FALLBACK_MODEL || "";   // по умолчанию только gemini-3.5-flash-lite (450/сутки, 25/мин)
const EXTRA = (process.env.GEMINI_EXTRA_MODELS || "").split(",").map(x => x.trim()).filter(Boolean);
const RPM_LIMIT = +process.env.AI_RPM_LIMIT || 22;     // лимит модели 25 запросов в минуту на всех (с запасом на повторы)
const HEDGE_MS = +process.env.GEMINI_HEDGE_MS || 5000;
const DAILY_LIMIT = +process.env.AI_DAILY_LIMIT || 15;     // вопросов на ученика в сутки
const DAILY_BUDGET = +process.env.AI_DAILY_BUDGET || 400;  // всего в сутки на всю школу
const url = (m, stream) => `https://generativelanguage.googleapis.com/v1beta/models/${m}:${stream ? "streamGenerateContent?alt=sse" : "generateContent"}`;

const CONTENT = DATA, SYSTEM = DATA.system;

/* Проверка подписи Telegram Mini App (initData) */
function checkInitData(initData) {
  const token = process.env.BOT_TOKEN;
  if (!initData || !token) return null;
  const p = new URLSearchParams(initData);
  const hash = p.get("hash"); p.delete("hash");
  const str = [...p.entries()].map(([k, v]) => `${k}=${v}`).sort().join("\n");
  const secret = crypto.createHmac("sha256", "WebAppData").update(token).digest();
  const calc = crypto.createHmac("sha256", secret).update(str).digest("hex");
  if (!hash || calc.length !== hash.length || !crypto.timingSafeEqual(Buffer.from(calc), Buffer.from(hash))) return null;
  if (Date.now() / 1000 - Number(p.get("auth_date") || 0) > 86400) return null;
  try { return JSON.parse(p.get("user")); } catch { return null; }
}

/* Лимиты: в памяти тёплого экземпляра (на Vercel это «по возможности»; жёсткий потолок — бесплатный лимит Google) */
const calls = new Map(), perDay = new Map(), total = new Map();
function limited(uid) {
  const now = Date.now(), day = new Date().toISOString().slice(0, 10);
  const q = (calls.get(uid) || []).filter(t => now - t < 60000);
  if (q.length >= 6) return "⏳ Кодик не успевает! Подожди минутку и спроси ещё раз.";
  const key = uid + ":" + day;
  if ((perDay.get(key) || 0) >= DAILY_LIMIT) return `🌙 Ты уже задал Кодику ${DAILY_LIMIT} вопросов — на сегодня хватит. Приходи завтра!`;
  if ((total.get(day) || 0) >= DAILY_BUDGET) return "🌙 Кодик сегодня очень устал — вопросов от всего класса слишком много. Попробуй завтра!";
  const rpm = (global.__rpm = (global.__rpm || []).filter(t => now - t < 60000));
  if (rpm.length >= RPM_LIMIT) return "⏳ Сейчас у Кодика очередь из вопросов. Подожди минутку и спроси ещё раз.";
  rpm.push(now);
  q.push(now); calls.set(uid, q);
  perDay.set(key, (perDay.get(key) || 0) + 1); total.set(day, (total.get(day) || 0) + 1);
  return null;
}
function refund(uid) {
  const day = new Date().toISOString().slice(0, 10), key = uid + ":" + day;
  if (perDay.get(key) > 0) { perDay.set(key, perDay.get(key) - 1); total.set(day, Math.max(0, (total.get(day) || 1) - 1)); }
}

const strip = s => String(s || "").replace(/<[^>]+>/g, "");

const KK_RULE = "\n\nЯЗЫК ОТВЕТА: ученик учится на казахском. Отвечай ТОЛЬКО на казахском языке (кириллица), используй школьную терминологию: айнымалы, цикл, алгоритм, ақпарат, деректер, бағдарлама. Никогда не пиши казахские слова латиницей (не «Salem», «ekranga», а «Сәлем», «экранға»); латиница допустима только внутри кода. Правило про русский язык выше заменяется этим.";

function buildSystem(grade, lid, qi) {
  let lesson = null, track = null;
  for (const t of CONTENT.tracks) for (const l of t.lessons) if (l.id === lid) { lesson = l; track = t; }
  let out = SYSTEM;
  const rep = (k, v) => { out = out.split("{" + k + "}").join(v); };
  rep("grade", grade || "?");
  if (!lesson) { rep("track", "не выбран"); rep("lesson", "общий вопрос"); rep("theory", "—"); rep("task", ""); return out; }
  let task = "";
  const q = Number.isInteger(qi) ? lesson.quiz[qi] : null;
  if (q) {
    const correct = q.input ? (q.answers || []).join(", ") : q.options[q.answer];
    const opts = q.input ? "" : "\nВарианты: " + q.options.join(" | ");
    const code = q.code ? `\nКод:\n${q.code}` : "";
    task = `ТЕКУЩЕЕ ЗАДАНИЕ УЧЕНИКА: ${q.q}${code}${opts}\nВЕРНЫЙ ОТВЕТ (только для тебя, НЕ СООБЩАЙ его ученику): ${correct}\nПояснение для тебя: ${q.explain || ""}`;
  }
  rep("track", track.title); rep("lesson", lesson.title); rep("theory", strip(lesson.theory).slice(0, 1500)); rep("task", task);
  return out;
}

const SAFETY = ["HARM_CATEGORY_HARASSMENT", "HARM_CATEGORY_HATE_SPEECH", "HARM_CATEGORY_SEXUALLY_EXPLICIT", "HARM_CATEGORY_DANGEROUS_CONTENT"]
  .map(category => ({ category, threshold: "BLOCK_LOW_AND_ABOVE" }));

/* гонка моделей: возвращает { r: Response|null, last: HTTP-статус последней ошибки } */
function race(models, mk, stream) {
  return new Promise(resolve => {
    const ctrls = []; let started = 0, pending = 0, last = 0, done = false, tick, total;
    const finish = v => { if (done) return; done = true; clearInterval(tick); clearTimeout(total); resolve(v); };
    const startNext = () => {
      if (done || started >= models.length) return false;
      const i = started++; pending++;
      const ac = ctrls[i] = new AbortController();
      fetch(url(models[i], stream), {
        method: "POST", headers: { "Content-Type": "application/json", "x-goog-api-key": process.env.GEMINI_API_KEY },
        body: JSON.stringify(mk(models[i])), signal: ac.signal,
      }).then(async r => {
        pending--;
        if (done) { try { r.body && r.body.cancel(); } catch {} return; }
        if (r.ok) { ctrls.forEach((c, j) => j !== i && c.abort()); return finish({ r, last }); }
        last = r.status;
        console.warn("Gemini", r.status, models[i], (await r.text().catch(() => "")).slice(0, 160));
        if (!startNext() && pending === 0) finish({ r: null, last });
      }).catch(e => {
        pending--;
        if (done) return;
        console.warn("Gemini net", models[i], e && e.name);
        if (!startNext() && pending === 0) finish({ r: null, last });
      });
      return true;
    };
    startNext();
    tick = setInterval(startNext, HEDGE_MS);
    total = setTimeout(() => { ctrls.forEach(c => c.abort()); finish({ r: null, last }); }, 24000);
  });
}

module.exports = async (req, res) => {
  res.setHeader("Cache-Control", "no-store");
  // проверка настройки: открыть в браузере https://ваш-сайт/api/ask — покажет, заданы ли переменные (сами значения не раскрываются)
  if (req.method === "GET") return res.json({ ok: true, botToken: !!process.env.BOT_TOKEN, geminiKey: !!process.env.GEMINI_API_KEY, model: MODEL });
  if (req.method !== "POST") return res.status(405).json({ error: "method" });
  if (!process.env.BOT_TOKEN) return res.status(500).json({ error: "BOT_TOKEN не задан в Vercel" });
  const user = checkInitData(req.headers["x-init-data"]);
  if (!user) return res.status(401).json({ error: "unauthorized" });
  const b0 = typeof req.body === "string" ? (() => { try { return JSON.parse(req.body); } catch { return {}; } })() : (req.body || {});
  const stream = b0.stream === true;
  // stream: ответ приходит текстом по кусочкам (ученик видит начало за ~1 с); иначе обычный JSON {answer}
  const reply = a => { if (res.headersSent) { res.end(); return; } if (stream) { res.setHeader("Content-Type", "text/plain; charset=utf-8"); res.end(a); } else res.json({ answer: a }); };
  if (!process.env.GEMINI_API_KEY) return reply("🤖 Кодик скоро проснётся! Учитель ещё не подключил ИИ-помощника. Пока загляни в теорию урока и видео — там всё есть 😉");
  try {
    const b = b0;
    const text = String(b.text || "").trim().slice(0, 600);
    if (!text) return reply("Напиши свой вопрос 🙂");
    const msg = limited(user.id);
    if (msg) return reply(msg);
    const lid = typeof b.lid === "string" ? b.lid : "";
    const qi = b.qi === "" || b.qi == null ? null : Number.parseInt(b.qi, 10);
    const grade = Math.min(11, Math.max(1, Number.parseInt(b.grade, 10) || 0)) || "?";
    const contents = (Array.isArray(b.history) ? b.history : []).slice(-6)
      .map(h => ({ role: h.role === "model" ? "model" : "user", parts: [{ text: String(h.text || "").slice(0, 500) }] }));
    contents.push({ role: "user", parts: [{ text }] });
    const base = {
      systemInstruction: { parts: [{ text: buildSystem(grade, lid, qi) + (b.lang === "kk" ? KK_RULE : "") }] },
      contents, safetySettings: SAFETY,
      generationConfig: { temperature: 0.6, maxOutputTokens: 400 },
    };
    // Модели Google то и дело отвечают 503 или зависают на 10–30 с. Поэтому гоним «наперегонки»:
    // стартуем первую модель, а если она не ответила за HEDGE_MS (или сразу вернула ошибку) — запускаем следующую.
    // Побеждает первая, что вернула 200; остальные запросы отменяются.
    let models = [...new Set([MODEL, FALLBACK, ...EXTRA].filter(Boolean))];
    if (models.length === 1) models = [models[0], models[0]];   // одна модель: при 503/зависании пробуем её же ещё раз
    const mk = m => ({ ...base, generationConfig: /lite|gemma/.test(m) ? base.generationConfig : { ...base.generationConfig, thinkingConfig: { thinkingBudget: 0 } } });
    const { r, last } = await race(models, mk, stream);
    if (!r) {
      refund(user.id);
      return reply(last === 429 ? "🌙 Кодик сейчас перегружен вопросами. Попробуй чуть позже!" : "😵 Кодик задумался и не смог ответить. Попробуй ещё раз чуть позже.");
    }
    const pick = d => (d?.candidates?.[0]?.content?.parts || []).filter(p => !p.thought).map(p => p.text || "").join("");
    if (!stream) {
      const d = await r.json().catch(() => ({}));
      if (!d?.candidates?.[0]?.content?.parts) return reply("🙈 Этот вопрос Кодику не подходит. Спроси что-нибудь по теме урока!");
      return reply(pick(d).trim() || "Давай попробуем иначе — переформулируй вопрос 🙂");
    }
    // потоковый режим: разбираем SSE от Gemini и сразу пересылаем текст
    res.statusCode = 200;
    res.setHeader("Content-Type", "text/plain; charset=utf-8");
    res.setHeader("X-Accel-Buffering", "no");
    const dec = new TextDecoder(); let buf = "", sent = "";
    for await (const chunk of r.body) {
      buf += dec.decode(chunk, { stream: true });
      let nl;
      while ((nl = buf.indexOf("\n")) >= 0) {
        const line = buf.slice(0, nl).trim(); buf = buf.slice(nl + 1);
        if (!line.startsWith("data:")) continue;
        try { const t = pick(JSON.parse(line.slice(5))); if (t) { sent += t; res.write(t); } } catch {}
      }
    }
    if (!sent.trim()) res.write("🙈 Этот вопрос Кодику не подходит. Спроси что-нибудь по теме урока!");
    return res.end();
  } catch (e) {
    refund(user.id);
    console.error("ask failed", e);
    return reply("📡 Нет связи с Кодиком. Попробуй позже.");
  }
};
