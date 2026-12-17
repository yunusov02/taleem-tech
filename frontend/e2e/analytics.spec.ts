import { expect, test, type Page } from '@playwright/test';

const isPhone = () => test.info().project.name === 'phone';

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

test('a talk with a student who may leave is written down', async ({ page }) => {
  await login(page, 'demo-menejer');
  await page.goto('/analytics?show=all');
  // The two projects run side by side: each talks with a student of its own.
  const rows = page.locator('tbody tr');
  await expect(rows.first()).toBeVisible();
  const row = isPhone() ? rows.last() : rows.first();
  const name = await row.getByRole('link').first().innerText();
  const note = `Kasal ekan ${Math.floor(Math.random() * 1e7)}`;
  await row.getByRole('button', { name: 'Gaplashdim' }).click();
  await page.getByLabel('Nima deyishdi').fill(note);
  await page.getByRole('radio', { name: '1 hafta' }).check({ force: true });
  await page.getByRole('button', { name: "Yozib qo'yish" }).click();
  await expect(page.getByText(note)).toBeVisible();

  await page.getByRole('button', { name: "Qo'ng'iroq qilinadiganlar" }).click();
  await expect(page.getByText(note)).toBeHidden();
  await expect(page.getByRole('link', { name: name.split('\n')[0] })).toBeHidden();
});

test('a director looks at the numbers and takes a list away', async ({ page }) => {
  await login(page, 'demo');
  await page.goto('/analytics');
  const open = (name: string) => page.getByRole('button', { name, exact: true }).click();
  await open('Prognoz');
  await expect(page.getByText('Odatdagidek kelib-ketsa')).toBeVisible();
  await open("O'quvchilar");
  await expect(page.getByRole('columnheader', { name: 'Shu oy' })).toBeVisible();
  await open('Reklama');
  await expect(page.getByText('Instagram: bepul sinov darsi')).toBeVisible();
  await open('Hisobotlar');
  const file = page.waitForEvent('download');
  await page
    .getByRole('listitem')
    .filter({ hasText: 'Kim, qachon, qancha' })
    .getByRole('link', { name: 'Excel' })
    .click();
  expect((await file).suggestedFilename()).toMatch(/^payments-.*\.xlsx$/);
  const paper = page.waitForEvent('popup');
  await page.getByRole('link', { name: 'PDF ni ochish' }).click();
  await paper;
});

test('a teacher has no analysis in the menu', async ({ page }) => {
  await login(page, 'demo-ustoz1');
  if (isPhone()) await page.getByRole('button', { name: 'Menyu' }).click();
  await expect(page.getByRole('link', { name: 'Guruhlar' })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Tahlil' })).toHaveCount(0);
});

test('a centre begins to compare itself and stops again', async ({ page }) => {
  // One answer for the whole centre: the two projects would disturb each other.
  test.skip(isPhone(), 'on the computer only');
  await login(page, 'kichik');
  await page.goto('/analytics?tab=compare');
  await page.getByRole('button', { name: 'Qatnashish' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Qatnashish' }).click();
  await expect(page.getByText("Markaz qo'shildi")).toBeVisible();
  await expect(page.getByRole('heading', { name: "Guruhlar to'lishi" })).toBeVisible();
  await page.getByRole('button', { name: 'Taqqoslashdan chiqish' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Taqqoslashdan chiqish' }).click();
  await expect(page.getByText('Markaz chiqdi')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Qatnashish' })).toBeVisible();
});
