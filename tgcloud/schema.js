import { table, integer, text, sql } from 'sdk/db';

// Пользователи бота: выбранный язык (ru | kk) и имя.
export const users = table('users', {
  tgId:    integer('tg_id').primaryKey(),
  name:    text('name'),
  lang:    text('lang'),
  created: integer('created_at', { mode: 'timestamp' }).default(sql`(unixepoch())`),
});
