import { api, kv, tasks } from 'sdk';

// Рассылка пачками по 25 человек: задача сама ставит себя в очередь на следующую пачку.
export default async function ({ text, cursor = null }, ctx) {
  const page = await kv.list({ prefix: 'u:', limit: 25, cursor });
  for (const key of page.keys) {
    try {
      await api.sendMessage({ chat_id: Number(key.slice(2)), text });
    } catch (e) {
      if (e.parameters && e.parameters.retry_after) {
        return tasks.enqueue(ctx.task.name, { text, cursor }, { delay: e.parameters.retry_after });
      }
    }
  }
  if (page.cursor !== null) await tasks.enqueue(ctx.task.name, { text, cursor: page.cursor });
}
