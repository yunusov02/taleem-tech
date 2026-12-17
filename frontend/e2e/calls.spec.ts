import { expect, test, type APIRequestContext, type Page } from '@playwright/test';

async function login(page: Page, name: string) {
  await page.goto('/login');
  const button = page.getByRole('button', { name: 'Parol bilan kirish' });
  const field = page.getByLabel('Login yoki telefon raqami');
  await expect(button.or(field)).toBeVisible();
  if (await button.isVisible()) await button.click();
  await field.fill(name);
  await page.getByLabel('Parol', { exact: true }).fill('password');
  await page.getByRole('button', { name: 'Kirish', exact: true }).click();
  await expect(page).not.toHaveURL(/login/);
}

/** Tells about one call, as OnlinePBX does. Its address is known to the director. */
async function telephone(request: APIRequestContext, extension: string) {
  const form = { username: 'demo', password: 'password' };
  const { access_token } = await (await request.post('/api/v1/auth/token', { form })).json();
  const headers = { Authorization: `Bearer ${access_token}` };
  const line = await (await request.get('/api/v1/phone-line', { headers })).json();
  const address = new URL(line.hook_url).pathname;
  const digits = String(Math.floor(Math.random() * 1e7)).padStart(7, '0');
  const number = `99893${digits}`;
  return {
    written: `+998 93 ${digits.slice(0, 3)} ${digits.slice(3, 5)} ${digits.slice(5)}`,
    digits,
    async tell(event: string, fields: Record<string, string> = {}) {
      const call = {
        event,
        uuid: `e2e-${digits}`,
        direction: 'inbound',
        caller: number,
        callee: extension,
        ...fields,
      };
      const answer = await request.post(address, { form: call });
      expect(answer.status(), await answer.text()).toBe(200);
    },
  };
}

// The projects run side by side: each of them has a telephone of its own, and not the
// one of demo-admin, who is busy in office.spec.ts.
const desk = () =>
  test.info().project.name === 'phone'
    ? { user: 'demo-menejer', extension: '102' }
    : { user: 'demo-marketing', extension: '103' };

// One after another: on a phone the card of a call lies over the list.
test.describe.configure({ mode: 'serial' });

test('a missed call waits until somebody answers for it', async ({ page, request }) => {
  const { user } = desk();
  const call = await telephone(request, '109'); // nobody sits there
  await call.tell('call_start', { callee: '998712000000' });
  await call.tell('call_missed');
  await login(page, user);
  await page.goto('/today');
  await page.getByText("Qayta qo'ng'iroq kutayotganlar").click();
  await expect(page).toHaveURL(/show=missed/);
  await page.getByRole('button', { name: call.written }).click();
  await page.getByRole('button', { name: "Qo'ng'iroq kerak emas" }).click();
  await expect(page.getByRole('button', { name: call.written })).toBeHidden();
});

test('a stranger calls, is written down and becomes a lead', async ({ page, request }) => {
  const { user, extension } = desk();
  const call = await telephone(request, extension);
  await login(page, user);
  await call.tell('call_start', { callee: '998712000000' });
  await call.tell('call_user_start');
  const card = page.locator('.live-call', { hasText: call.written });
  await expect(card.getByText("Sizga qo'ng'iroq qilishyapti")).toBeVisible();
  await expect(card.getByRole('link', { name: 'Lidni ochish' })).toBeVisible();

  await call.tell('call_answered');
  await expect(card.getByText('Gaplashyapsiz')).toBeVisible();
  await card.getByRole('button', { name: "Yig'ish" }).click();
  await expect(card.getByLabel('Izoh')).toBeHidden();
  await card.getByRole('button', { name: 'Ochish' }).click();
  await card.getByLabel('Izoh').fill("Ertalabki guruhni so'radi");
  await call.tell('call_end', { dialog_duration: '95', call_duration: '101' });
  await expect(card.getByText('Suhbat tugadi, 1:35')).toBeVisible();
  await expect(card.getByLabel('Izoh')).toHaveValue("Ertalabki guruhni so'radi");
  await card.getByRole('button', { name: 'Saqlash' }).click();
  await expect(card).toBeHidden();
  await page.reload();
  await expect(page.locator('.live-calls')).toBeAttached();
  await expect(card).toBeHidden();

  await page.goto(`/calls?q=${call.digits}`);
  await page.getByRole('button', { name: call.written }).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog.getByLabel('Izoh')).toHaveValue("Ertalabki guruhni so'radi");
  await dialog.getByRole('link', { name: 'Sahifasini ochish' }).click();
  await expect(page).toHaveURL(/\/leads\//);
  await expect(page.getByText("Qo'ng'iroq", { exact: true })).toBeVisible();
  await expect(page.getByText(/1:35, /)).toBeVisible();
});
