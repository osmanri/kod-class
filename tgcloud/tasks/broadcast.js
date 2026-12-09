import { api, db, tasks } from 'sdk';
import { gt, asc } from 'sdk/db';
import { users } from '../schema.js';

// Рассылка пачками по 25 человек: задача сама ставит себя в очередь на следующую пачку.
export default async function ({ text, cursor = 0 }, ctx) {
  const rows = await db.select().from(users).where(gt(users.tgId, cursor)).orderBy(asc(users.tgId)).limit(25).all();
  for (const r of rows) {
    try {
      await api.sendMessage({ chat_id: r.tgId, text });
    } catch (e) {
      if (e.parameters && e.parameters.retry_after) {
        return tasks.enqueue(ctx.task.name, { text, cursor }, { delay: e.parameters.retry_after });
      }
    }
    cursor = r.tgId;
  }
  if (rows.length) await tasks.enqueue(ctx.task.name, { text, cursor });
}
