/* Кодик для Mini App на Vercel (то же, что assistant.py в боте).
   Переменные окружения (Vercel → Settings → Environment Variables):
     GEMINI_API_KEY   — ключ Google AI Studio (обязательно)
     BOT_TOKEN        — токен бота: нужен, чтобы проверять, что запрос пришёл из Telegram (обязательно)
     GEMINI_MODEL, GEMINI_FALLBACK_MODEL, AI_DAILY_LIMIT, AI_DAILY_BUDGET — по желанию */
const crypto = require("crypto");
const DATA = require("./_data.json");   // системный промпт и уроки; обновляется командой python tools/export_prompt.py

const MODEL = process.env.GEMINI_MODEL || "gemini-3.5-flash-lite";
const FALLBACK = process.env.GEMINI_FALLBACK_MODEL || "gemini-3.5-flash";
const DAILY_LIMIT = +process.env.AI_DAILY_LIMIT || 15;     // вопросов на ученика в сутки
const DAILY_BUDGET = +process.env.AI_DAILY_BUDGET || 450;  // всего в сутки на всю школу
const url = m => `https://generativelanguage.googleapis.com/v1beta/models/${m}:generateContent`;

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
  q.push(now); calls.set(uid, q);
  perDay.set(key, (perDay.get(key) || 0) + 1); total.set(day, (total.get(day) || 0) + 1);
  return null;
}
function refund(uid) {
  const day = new Date().toISOString().slice(0, 10), key = uid + ":" + day;
  if (perDay.get(key) > 0) { perDay.set(key, perDay.get(key) - 1); total.set(day, Math.max(0, (total.get(day) || 1) - 1)); }
}

const strip = s => String(s || "").replace(/<[^>]+>/g, "");

const KK_RULE = "\n\nЯЗЫК ОТВЕТА: ученик учится на казахском. Отвечай ТОЛЬКО на казахском языке (кириллица), используй школьную терминологию: айнымалы, цикл, алгоритм, ақпарат, деректер, бағдарлама. Правило про русский язык выше заменяется этим.";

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

module.exports = async (req, res) => {
  res.setHeader("Cache-Control", "no-store");
  // проверка настройки: открыть в браузере https://ваш-сайт/api/ask — покажет, заданы ли переменные (сами значения не раскрываются)
  if (req.method === "GET") return res.json({ ok: true, botToken: !!process.env.BOT_TOKEN, geminiKey: !!process.env.GEMINI_API_KEY, model: MODEL });
  if (req.method !== "POST") return res.status(405).json({ error: "method" });
  if (!process.env.BOT_TOKEN) return res.status(500).json({ error: "BOT_TOKEN не задан в Vercel" });
  const user = checkInitData(req.headers["x-init-data"]);
  if (!user) return res.status(401).json({ error: "unauthorized" });
  if (!process.env.GEMINI_API_KEY) return res.json({ answer: "🤖 Кодик скоро проснётся! Учитель ещё не подключил ИИ-помощника. Пока загляни в теорию урока и видео — там всё есть 😉" });
  try {
    const b = typeof req.body === "string" ? JSON.parse(req.body) : (req.body || {});
    const text = String(b.text || "").trim().slice(0, 600);
    if (!text) return res.json({ answer: "Напиши свой вопрос 🙂" });
    const msg = limited(user.id);
    if (msg) return res.json({ answer: msg });
    const lid = typeof b.lid === "string" ? b.lid : "";
    const qi = b.qi === "" || b.qi == null ? null : Number.parseInt(b.qi, 10);
    const grade = Math.min(11, Math.max(1, Number.parseInt(b.grade, 10) || 0)) || "?";
    const contents = (Array.isArray(b.history) ? b.history : []).slice(-8)
      .map(h => ({ role: h.role === "model" ? "model" : "user", parts: [{ text: String(h.text || "").slice(0, 600) }] }));
    contents.push({ role: "user", parts: [{ text }] });
    const base = {
      systemInstruction: { parts: [{ text: buildSystem(grade, lid, qi) + (b.lang === "kk" ? KK_RULE : "") }] },
      contents, safetySettings: SAFETY,
      generationConfig: { temperature: 0.6, maxOutputTokens: 500 },
    };
    const models = [...new Set([MODEL, FALLBACK].filter(Boolean))];
    let data = null;
    for (let i = 0; i < models.length; i++) {
      const body = { ...base };
      if (!models[i].includes("lite")) body.generationConfig = { ...base.generationConfig, thinkingConfig: { thinkingBudget: 0 } };
      const r = await fetch(url(models[i]), {
        method: "POST", headers: { "Content-Type": "application/json", "x-goog-api-key": process.env.GEMINI_API_KEY },
        body: JSON.stringify(body), signal: AbortSignal.timeout(20000),
      });
      const d = await r.json().catch(() => ({}));
      if (r.ok) { data = d; break; }
      console.warn("Gemini", r.status, models[i], JSON.stringify(d).slice(0, 200));
      if ([429, 500, 503].includes(r.status) && i + 1 < models.length) continue;
      refund(user.id);
      return res.json({ answer: r.status === 429 ? "🌙 Кодик сейчас перегружен вопросами. Попробуй чуть позже!" : "😵 Кодик задумался и не смог ответить. Попробуй ещё раз чуть позже." });
    }
    const parts = data?.candidates?.[0]?.content?.parts;
    if (!parts) return res.json({ answer: "🙈 Этот вопрос Кодику не подходит. Спроси что-нибудь по теме урока!" });
    const answer = parts.filter(p => !p.thought).map(p => p.text || "").join("").trim();
    return res.json({ answer: answer || "Давай попробуем иначе — переформулируй вопрос 🙂" });
  } catch (e) {
    refund(user.id);
    console.error("ask failed", e);
    return res.json({ answer: "📡 Нет связи с Кодиком. Попробуй позже." });
  }
};
