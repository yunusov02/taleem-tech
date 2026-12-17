import { randomUUID } from 'node:crypto';
import { expect, test, type Page } from '@playwright/test';

async function enter(page: Page, login: string) {
  await page.goto('/login');
  const button = page.getByRole('button', { name: 'Parol bilan kirish' });
  const field = page.getByLabel('Login yoki telefon raqami');
  await expect(button.or(field)).toBeVisible();
  if (await button.isVisible()) await button.click();
  await field.fill(login);
  await page.getByLabel('Parol', { exact: true }).fill('password');
  await page.getByRole('button', { name: 'Kirish', exact: true }).click();
  await expect(page).not.toHaveURL(/login/);
}

// A centre has one address and one colour, so each project takes its own centre.
test.beforeEach(async ({ page }, { project }) => {
  await enter(page, project.name === 'phone' ? 'demo' : 'kichik');
  await page.goto('/settings');
});

test('the colour of the centre is everywhere at once', async ({ page }) => {
  const root = page.locator('html');
  for (const [name, code] of [
    ['Qizil', 'red'],
    ["Ko'k", 'blue'],
  ] as const) {
    await page.getByRole('radio', { name, exact: true }).check({ force: true });
    const form = page.locator('form', { has: page.getByLabel('Markaz nomi') });
    await form.getByRole('button', { name: 'Saqlash' }).click();
    await expect(root).toHaveAttribute('data-colour', code);
  }
  await page.reload();
  await expect(root).toHaveAttribute('data-colour', 'blue');
});

test('an own address is asked for, looked at and given up', async ({ page }) => {
  const sheet = page.locator('.sheet', {
    has: page.getByRole('heading', { name: "Markazning o'z manzili" }),
  });
  const given = sheet.getByRole('button', { name: 'Uzish' });
  await expect(sheet.getByLabel('Domen').or(given)).toBeVisible();
  if (await given.isVisible()) {
    await given.click();
    await page.getByRole('dialog').getByRole('button', { name: 'Uzish' }).click();
  }

  const name = `e2e-${randomUUID().slice(0, 8)}.example`;
  await sheet.getByLabel('Domen').fill('tizm.qtest.uz');
  await sheet.getByRole('button', { name: 'Ulash' }).click();
  await expect(
    sheet.getByRole('alert').or(sheet.locator('.field__error')).first(),
  ).toBeVisible();

  await sheet.getByLabel('Domen').fill(`https://${name.toUpperCase()}/login`);
  await sheet.getByRole('button', { name: 'Ulash' }).click();
  await expect(sheet.getByText(name, { exact: true })).toBeVisible();
  await expect(sheet.getByText('DNS kutilmoqda')).toBeVisible();
  await expect(sheet.getByLabel('Nomi').first()).toHaveValue(`_tizm.${name}`);
  await expect(sheet.getByLabel('Qiymati').first()).toHaveValue(/^tizm-[\da-f]{32}$/);

  await sheet.getByRole('button', { name: 'Tekshirish' }).click();
  // The server really asks the DNS, and nobody answers for this name.
  await expect(sheet.locator('.notice')).toBeVisible({ timeout: 20_000 });

  await sheet.getByRole('button', { name: 'Uzish' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Uzish' }).click();
  await expect(sheet.getByLabel('Domen')).toBeVisible();
});
