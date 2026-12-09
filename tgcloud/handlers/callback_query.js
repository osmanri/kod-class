import { api } from 'sdk';
import { T, getLang, saveUser, guard, edit, setMenuButton, mainKb, backKb, kodikKb, langKb } from '../lib/ui.js';

export default async function (cb) {
  if (!cb.message) {
    await api.answerCallbackQuery({ callback_query_id: cb.id });
    return;
  }
  await guard(cb.message.chat.id, () => run(cb));
}

async function run(cb) {
  const uid = cb.from.id;
  const data = cb.data || '';
  const saved = await getLang(uid);
  let lang = saved || 'ru';

  if (data.startsWith('setlang:')) {
    lang = data.split(':')[1] === 'kk' ? 'kk' : 'ru';
    await saveUser(uid, cb.from.first_name || 'Ученик', lang);
    await api.answerCallbackQuery({ callback_query_id: cb.id, text: T[lang].lang_done });
    await setMenuButton(uid, lang);
    return edit(cb, lang, T[lang].welcome, mainKb(lang));
  }

  await api.answerCallbackQuery({ callback_query_id: cb.id });
  if (data === 'home')  return edit(cb, lang, T[lang].welcome, mainKb(lang));
  if (data === 'help')  return edit(cb, lang, T[lang].help_t, backKb(lang));
  if (data === 'kodik') return edit(cb, lang, T[lang].kodik_t, kodikKb(lang));
  if (data === 'lang')  return edit(cb, lang, T[lang].lang_t, langKb(lang, !!saved));
}
