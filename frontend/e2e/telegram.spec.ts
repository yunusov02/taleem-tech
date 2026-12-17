import { createHmac, type BinaryLike } from 'node:crypto';
import { expect, test, type APIRequestContext, type Page } from '@playwright/test';

// The same values as the API has: here the test plays the part of Telegram.
const { TELEGRAM_BOT_TOKEN: BOT = '', SECRET_KEY = '' } = process.env;
test.skip(!BOT || !SECRET_KEY, 'Needs TELEGRAM_BOT_TOKEN and SECRET_KEY of the API');

const API = '/api/v1';
const hmac = (key: BinaryLike, text: string) => createHmac('sha256', key).update(text);

async function staff(request: APIRequestContext) {
  const form = { username: 'demo', password: 'password' };
  const { access_token } = await (await request.post(`${API}/auth/token`, { form })).json();
  return async (path: string) => {
    const headers = { Authorization: `Bearer ${access_token}` };
    return (await request.get(API + path, { headers })).json();
  };
}

/** The person sends the bot their number. */
async function share(request: APIRequestContext, id: number, phone: string) {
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
async function open(page: Page, id: number) {
  const fields = new Map([
    ['auth_date', String(Math.floor(Date.now() / 1000))],
    ['user', JSON.stringify({ id, first_name: 'Test', language_code: 'uz' })],
  ]);
  const text = [...fields].map(([name, value]) => `${name}=${value}`).join('\n');
  fields.set('hash', hmac(hmac('WebAppData', BOT).digest(), text).digest('hex'));
  const data = encodeURIComponent(new URLSearchParams([...fields]).toString());
  await page.goto(`/tg#tgWebAppData=${data}&tgWebAppPlatform=android`);
}

// The two projects run side by side, and a number belongs to one account only.
const isPhone = () => test.info().project.name === 'phone';

test('a parent opens Tizm in Telegram', async ({ page, request }) => {
  const id = isPhone() ? 9001 : 9002;
  const get = await staff(request);
  const { items } = await get('/students?debtors=true&status=active');
  // Other tests add students too, but nobody answers for those.
  let student;
  for (const { id: studentId } of isPhone() ? items : items.toReversed()) {
    student = await get(`/students/${studentId}`);
    if (student.guardians.length) break;
  }
  await share(request, id, student.guardians[0].phone_number);

  await open(page, id);
  await expect(page).toHaveURL(/\/family/);
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
  // A mother of two sees one child at a time.
  await page.goto(`/family?student=${student.id}`);
  await expect(page.getByText("To'lanishi kerak")).toBeVisible();
  for (const name of ['Yaqin darslar', 'Davomat', "To'lovlar va hisob"])
    await expect(page.getByRole('heading', { name })).toBeVisible();

  await page.reload(); // the address has no data of Telegram any more
  await expect(page.getByRole('heading', { name: 'Yaqin darslar' })).toBeVisible();
});

test('a teacher works in Telegram without a password', async ({ page, request }) => {
  const id = isPhone() ? 9003 : 9004;
  const get = await staff(request);
  const { items } = await get('/staff?limit=100');
  const username = isPhone() ? 'demo-ustoz1' : 'demo-ustoz2';
  const teacher = items.find((row: { username: string }) => row.username === username);
  await share(request, id, teacher.phone_number);

  await open(page, id);
  await expect(page).toHaveURL(/\/today$/);
  await page.goto('/lessons');
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Darslar');
});

test('a stranger is told what to do', async ({ page }) => {
  await open(page, 9999);
  await expect(page.getByText('Avval telefon raqamingizni yuboring')).toBeVisible();
});
