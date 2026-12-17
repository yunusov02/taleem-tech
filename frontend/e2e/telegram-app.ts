import { createHmac, type BinaryLike } from 'node:crypto';
import { expect, type APIRequestContext, type Page } from '@playwright/test';

// The same values as the API has: here the test plays the part of Telegram.
const { TELEGRAM_BOT_TOKEN: BOT = '', SECRET_KEY = '' } = process.env;
export const CANNOT_PLAY = !BOT || !SECRET_KEY;
export const NEEDS = 'Needs TELEGRAM_BOT_TOKEN and SECRET_KEY of the API';

const API = '/api/v1';
const hmac = (key: BinaryLike, text: string) => createHmac('sha256', key).update(text);

export async function staff(request: APIRequestContext) {
  const form = { username: 'demo', password: 'password' };
  const { access_token } = await (await request.post(`${API}/auth/token`, { form })).json();
  return async (method: string, path: string, data?: object) => {
    const headers = { Authorization: `Bearer ${access_token}` };
    const answer = await request.fetch(API + path, { method, data, headers });
    expect(answer.ok(), `${method} ${path}: ${await answer.text()}`).toBe(true);
    return answer.status() === 204 ? null : answer.json();
  };
}

/** The person sends the bot their number. */
export async function share(request: APIRequestContext, id: number, phone: string) {
  const answer = await request.post(`${API}/telegram/webhook`, {
    headers: {
      'X-Telegram-Bot-Api-Secret-Token': hmac(SECRET_KEY, `telegram:${BOT}`).digest('hex'),
    },
    data: {
      message: {
        from: { id, first_name: 'Test' },
        chat: { id, type: 'private' },
        contact: { user_id: id, phone_number: phone.replace('+', '') },
      },
    },
  });
  expect(answer.ok()).toBe(true);
}

/** Telegram opens the Mini App and signs who it is. */
export async function open(page: Page, id: number) {
  const fields = new Map([
    ['auth_date', String(Math.floor(Date.now() / 1000))],
    ['user', JSON.stringify({ id, first_name: 'Test', language_code: 'uz' })],
  ]);
  const text = [...fields].map(([name, value]) => `${name}=${value}`).join('\n');
  fields.set('hash', hmac(hmac('WebAppData', BOT).digest(), text).digest('hex'));
  const data = encodeURIComponent(new URLSearchParams([...fields]).toString());
  await page.goto(`/tg#tgWebAppData=${data}&tgWebAppPlatform=android`);
}
