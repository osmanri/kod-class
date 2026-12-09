import { api, kv } from 'sdk';

export const APP = 'https://kod-class.vercel.app';
// Telegram-ID администраторов (для /broadcast), например [123456789]. Свой ID покажет команда /myid.
export const ADMIN_IDS = [];

export const T = {
  ru: {
    open: 'Открыть InfoBilim', kodik: 'Спросить Кодика', help: 'Помощь', lang: 'Язык', back: 'Назад', lessons: 'К урокам',
    welcome: '<b>InfoBilim</b>\n\nУроки информатики и программирования для 1–11 классов и подготовка к ҰБТ — на русском и казахском.\nВсё обучение внутри приложения, прогресс сохраняется за тобой.',
    help_t: 'Как это работает\n\n• Нажми «Открыть InfoBilim» — выбери класс и учись.\n• Прогресс, звёзды и значки сохраняются в твоём Telegram-аккаунте.\n• Кодик подскажет, если застрял: открой любой урок и спроси его там.\n\nКоманды: /start · /kodik · /help',
    kodik_t: '<b>Кодик живёт в приложении</b>\nОткрой любой урок и нажми на Кодика: он подскажет по информатике, Python или Scratch, но готовый ответ на задание не скажет.',
    lang_t: 'Выбери язык бота и приложения', lang_done: 'Язык: русский',
  },
  kk: {
    open: 'InfoBilim ашу', kodik: 'Кодиктен сұрау', help: 'Көмек', lang: 'Тіл', back: 'Артқа', lessons: 'Сабақтарға',
    welcome: '<b>InfoBilim</b>\n\n1–11 сыныптарға арналған информатика және бағдарламалау сабақтары мен ҰБТ-ға дайындық — қазақ және орыс тілдерінде.\nОқу толығымен қосымшаның ішінде, прогресің өзіңде сақталады.',
    help_t: 'Қалай жұмыс істейді\n\n• «InfoBilim ашу» түймесін бас, сыныбыңды таңда да оқы.\n• Прогресс, жұлдыздар мен белгілер Telegram аккаунтыңда сақталады.\n• Қиналсаң, Кодик көмектеседі: кез келген сабақты аш та, одан сұра.\n\nПәрмендер: /start · /kodik · /help',
    kodik_t: '<b>Кодик қосымшада тұрады</b>\nКез келген сабақты аш та, Кодикті бас: ол информатика, Python немесе Scratch туралы кеңес береді, бірақ дайын жауапты айтпайды.',
    lang_t: 'Бот пен қосымша тілін таңда', lang_done: 'Тіл: қазақша',
  },
};
export const LANG_FIRST = '<b>InfoBilim</b>\n\nТілді таңдаңыз · Выберите язык';

// Пользователи лежат в kv (ключ u:<id>) — таблицы и миграции не нужны.
export async function getLang(uid) {
  const u = await kv.get(`u:${uid}`, { consistent: true });
  return u && u.lang ? u.lang : null;
}

export async function saveUser(uid, name, lang) {
  const old = await kv.get(`u:${uid}`, { consistent: true });
  await kv.set(`u:${uid}`, { name, lang: lang || (old && old.lang) || null });
}

// Если что-то сломается, бот напишет причину в чат (так проще найти ошибку).
export async function guard(chatId, fn) {
  try {
    await fn();
  } catch (e) {
    console.error(e);
    try { await api.sendMessage({ chat_id: chatId, text: `Ошибка бота: ${e && e.message ? e.message : e}` }); } catch (e2) { /* ничего */ }
  }
}

const appUrl = (lang) => `${APP}/?lang=${lang}`;
const openBtn = (lang, text) => ({ text: text || T[lang].open, web_app: { url: appUrl(lang) } });
const btn = (lang, key, data) => ({ text: T[lang][key], callback_data: data });

export const mainKb  = (l) => ({ inline_keyboard: [[openBtn(l)], [btn(l, 'kodik', 'kodik'), btn(l, 'help', 'help')], [btn(l, 'lang', 'lang')]] });
export const kodikKb = (l) => ({ inline_keyboard: [[openBtn(l, T[l].lessons)], [btn(l, 'back', 'home')]] });
export const backKb  = (l) => ({ inline_keyboard: [[openBtn(l)], [btn(l, 'back', 'home')]] });
export const langKb  = (l, withBack) => ({
  inline_keyboard: [[{ text: 'Русский', callback_data: 'setlang:ru' }, { text: 'Қазақша', callback_data: 'setlang:kk' }]]
    .concat(withBack ? [[btn(l, 'back', 'home')]] : []),
});

const banner = (lang) => `${APP}/banners/brand_${lang === 'kk' ? 'kk' : 'ru'}.png`;

async function drop(chatId, mid) {
  if (!mid) return;
  try { await api.deleteMessage({ chat_id: chatId, message_id: mid }); } catch (e) { /* уже удалено */ }
}

// Один экран за раз: удаляем сообщение пользователя и прошлый экран бота, шлём новый с баннером.
export async function show(chatId, lang, text, markup, dropIds = []) {
  const last = await kv.get(`last:${chatId}`);
  for (const mid of [...dropIds, last]) await drop(chatId, mid);
  let m;
  try {
    m = await api.sendPhoto({ chat_id: chatId, photo: banner(lang), caption: text, parse_mode: 'HTML', reply_markup: markup });
  } catch (e) {
    m = await api.sendMessage({ chat_id: chatId, text, parse_mode: 'HTML', reply_markup: markup });
  }
  await kv.set(`last:${chatId}`, m.message_id, { ttl: 2592000 });
}

// Меняем экран на месте (из кнопки). Если не вышло — шлём новый.
export async function edit(cb, lang, text, markup) {
  const chatId = cb.message.chat.id;
  const mid = cb.message.message_id;
  try {
    await api.editMessageMedia({
      chat_id: chatId, message_id: mid,
      media: { type: 'photo', media: banner(lang), caption: text, parse_mode: 'HTML' },
      reply_markup: markup,
    });
    await kv.set(`last:${chatId}`, mid, { ttl: 2592000 });
  } catch (e) {
    await show(chatId, lang, text, markup, [mid]);
  }
}

export async function setMenuButton(uid, lang) {
  try {
    await api.setChatMenuButton({ chat_id: uid, menu_button: { type: 'web_app', text: 'InfoBilim', web_app: { url: appUrl(lang) } } });
  } catch (e) { console.warn('menu button not set'); }
}
