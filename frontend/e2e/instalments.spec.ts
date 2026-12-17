import { expect, test } from '@playwright/test';
import { lessonToday } from './lesson-today';
import { CANNOT_PLAY, NEEDS, open, share, staff } from './telegram-app';

test.skip(CANNOT_PLAY, NEEDS);

test('a debt is divided, and the parents see its parts', async ({ page, browser, request }) => {
  const isPhone = test.info().project.name === 'phone';
  const call = await staff(request);
  const phone = `+99890${String(Math.floor(Math.random() * 1e7)).padStart(7, '0')}`;
  const { lesson, student } = await lessonToday(call, phone);
  const marks = [{ student_id: student.id, status: 'present' }];
  await call('PUT', `/lessons/${lesson}/attendance`, { marks }); // now there is a debt

  await page.goto('/login');
  const button = page.getByRole('button', { name: 'Parol bilan kirish' });
  const field = page.getByLabel('Login yoki telefon raqami');
  await expect(button.or(field)).toBeVisible();
  if (await button.isVisible()) await button.click();
  await field.fill('demo-moliya');
  await page.getByLabel('Parol', { exact: true }).fill('password');
  await page.getByRole('button', { name: 'Kirish', exact: true }).click();
  await expect(page).not.toHaveURL(/login/);

  await page.goto(`/students/${student.id}`);
  await page.getByRole('button', { name: "Bo'lib to'lashga kelishish" }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByLabel('Necha qism').selectOption('2');
  const last = dialog.getByLabel("2-to'lov summasi");
  await last.fill('99000000');
  await expect(dialog.getByText(/Bu qarzdan .* ko'p/)).toBeVisible();
  await dialog.getByRole('button', { name: 'Kelishish', exact: true }).click();
  await expect(
    dialog.getByText("Qismlar yig'indisi qarzdan katta", { exact: false }),
  ).toBeVisible();
  await dialog.getByLabel('Qanday oraliqda').selectOption('week'); // divides anew
  await expect(dialog.getByText(/Bu qarzdan .* ko'p/)).toBeHidden();
  await dialog.getByRole('button', { name: 'Kelishish', exact: true }).click();
  await expect(dialog).toBeHidden();
  const parts = page.locator('.instalments__parts > li');
  await expect(parts).toHaveCount(2);

  await page.goto('/debtors?parts=kept');
  const name = `${student.first_name} ${student.last_name}`;
  await expect(page.getByText(name).first()).toBeVisible();

  const mother = await (await browser.newContext()).newPage();
  const telegramId = isPhone ? 9011 : 9012;
  await share(request, telegramId, phone);
  await open(mother, telegramId);
  await expect(mother).toHaveURL(/\/family/);
  await mother.goto(`/family?student=${student.id}`);
  await expect(mother.getByRole('heading', { name: "Bo'lib to'lash" })).toBeVisible();
  await expect(mother.locator('.instalments__parts > li')).toHaveCount(2);
  await mother.screenshot({
    path: `test-results/family-${isPhone ? 'phone' : 'computer'}.png`,
  });

  await page.goto(`/students/${student.id}`);
  const head = page.locator('.instalments__head');
  await head.getByRole('button', { name: 'Amallar' }).click();
  await head.getByRole('button', { name: 'Bekor qilish' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Bekor qilish' }).click();
  await expect(page.getByRole('button', { name: "Bo'lib to'lashga kelishish" })).toBeVisible();
});
