import { expect, test, type Page } from '@playwright/test';
import { lessonToday } from './lesson-today';

/** What an interface without internet cannot do. */
async function prepareLesson(page: Page) {
  let csrf = '';
  const call = async (method: string, path: string, data?: object) => {
    const answer = await page.request.fetch(`/api/v1${path}`, {
      method,
      data,
      headers: { 'X-CSRF-Token': csrf },
    });
    expect(answer.ok(), `${method} ${path}: ${await answer.text()}`).toBe(true);
    return answer.status() === 204 ? null : answer.json();
  };
  csrf = (await call('GET', '/auth/me')).csrf_token;
  return lessonToday(call);
}

test('attendance without internet', async ({ page, context }) => {
  await page.goto('/login');
  const withPassword = page.getByRole('button', { name: 'Parol bilan kirish' });
  const field = page.getByLabel('Login yoki telefon raqami');
  await expect(withPassword.or(field)).toBeVisible();
  if (await withPassword.isVisible()) await withPassword.click();
  await field.fill('demo-admin');
  await page.getByLabel('Parol').fill('password');
  await page.getByRole('button', { name: 'Kirish', exact: true }).click();
  await expect(page).toHaveURL(/\/today$/);

  const { lesson, group } = await prepareLesson(page);
  await page.goto(`/lessons/${lesson}`);
  await expect(page.getByRole('heading', { name: group })).toBeVisible();
  await page.evaluate(() => navigator.serviceWorker.ready.then(() => null));
  await expect
    .poll(() => page.evaluate(() => navigator.serviceWorker.controller !== null))
    .toBe(true);

  await test.step('the internet is off', async () => {
    // The page of a centre has the same address, and must not be kept as the interface.
    await page.goto('/c/demo-akademiya');
    await expect(page.getByRole('link', { name: 'Ariza qoldirish' })).toBeVisible();
    await context.setOffline(true);
    await page.goto(`/lessons/${lesson}`);
    await expect(page.getByRole('heading', { name: group })).toBeVisible();
    await expect(page.getByText("Internet yo'q.")).toBeVisible();
    await page.getByRole('button', { name: 'Hammasi keldi' }).click();
    await page.getByRole('button', { name: 'Davomatni saqlash' }).click();
    await expect(page.getByText("Internet kelganda o'zi yuboriladi.")).toBeVisible();
  });

  await test.step('it waits, whatever happens to the page', async () => {
    await page.reload();
    await expect(page.getByText(/hali yuborilmagan/)).toBeVisible();
    await expect(page.getByRole('radio', { name: 'Keldi', exact: true })).toBeChecked();
  });

  await test.step('the internet is back', async () => {
    await context.setOffline(false);
    await expect(page.getByText('1 ta dars davomati yuborildi')).toBeVisible();
    await expect(page.getByText("Internet yo'q.")).toBeHidden();
    const saved = await page.request.get(`/api/v1/lessons/${lesson}`);
    expect((await saved.json()).roster[0].status).toBe('present');
  });
});
