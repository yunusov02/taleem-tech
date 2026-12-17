import { randomUUID } from 'node:crypto';
import { expect, test, type Browser, type Page } from '@playwright/test';

async function enter(browser: Browser, login: string, isPhone: boolean): Promise<Page> {
  const context = await browser.newContext({
    baseURL: 'http://localhost:5198',
    timezoneId: 'Asia/Tashkent',
    viewport: isPhone ? { width: 390, height: 844 } : { width: 1280, height: 800 },
  });
  const page = await context.newPage();
  await page.goto('/login');
  const button = page.getByRole('button', { name: 'Parol bilan kirish' });
  const field = page.getByLabel('Login yoki telefon raqami');
  await expect(button.or(field)).toBeVisible();
  if (await button.isVisible()) await button.click();
  await field.fill(login);
  await page.getByLabel('Parol', { exact: true }).fill('password');
  await page.getByRole('button', { name: 'Kirish', exact: true }).click();
  await expect(page).not.toHaveURL(/login/);
  return page;
}

async function write(page: Page, text: string) {
  await page.getByLabel('Xabar yozing').fill(text);
  await page.getByRole('button', { name: 'Yuborish', exact: true }).click();
  await expect(page.getByRole('log').getByText(text)).toBeVisible();
}

test('a group talks, and nobody else sees it', async ({ browser }, { project }) => {
  const isPhone = project.name === 'phone';
  const name = `Guruh ${randomUUID().slice(0, 8)}`;
  const hr = await enter(browser, 'demo-hr', isPhone);
  await hr.goto('/chat');
  await hr.getByRole('button', { name: 'Yangi suhbat' }).click();
  const dialog = hr.getByRole('dialog');
  await dialog.getByRole('button', { name: 'Yangi guruh' }).click();
  await dialog.getByLabel('Guruh nomi').fill(name);
  for (const role of ['moliya', "o'qituvchi"]) {
    await dialog.getByLabel('Ism yoki lavozim').fill(role);
    await dialog.locator('.members button').first().click();
  }
  await expect(dialog.getByText('Tanlandi: 2')).toBeVisible();
  await dialog.getByRole('button', { name: 'Guruh ochish' }).click();
  await expect(hr.getByRole('heading', { name })).toBeVisible();

  await write(hr, 'Salom, hammaga!');
  await expect(hr.getByText('Yuborildi')).toBeVisible();

  const finance = await enter(browser, 'demo-moliya', isPhone);
  await finance.goto('/chat');
  await finance.getByRole('link', { name: new RegExp(name) }).click();
  await expect(finance.getByRole('log').getByText('Salom, hammaga!')).toBeVisible();
  await expect(hr.getByText("1 kishi o'qidi")).toBeVisible({ timeout: 10_000 });
  await write(finance, 'Mana: https://example.com/hisobot');
  const link = hr.getByRole('log').getByRole('link', { name: 'https://example.com/hisobot' });
  await expect(link).toHaveAttribute('target', '_blank', { timeout: 10_000 });

  // One's own message is changed.
  const own = hr.locator('.bubble').filter({ hasText: 'Salom, hammaga!' });
  await own.hover();
  await own.getByRole('button', { name: 'Amallar' }).click();
  await hr.getByRole('button', { name: 'Tahrirlash' }).click();
  await hr.getByLabel('Xabar yozing').fill('Assalomu alaykum!');
  await hr.getByRole('button', { name: 'Saqlash' }).click();
  await expect(finance.getByRole('log').getByText('Assalomu alaykum!')).toBeVisible({ timeout: 10_000 });

  // The director is not in this group.
  const director = await enter(browser, 'demo', isPhone);
  await director.goto('/chat');
  await expect(director.getByRole('link', { name: /Qabul|O'qituvchilar/ }).first()).toBeVisible();
  await expect(director.getByRole('link', { name: new RegExp(name) })).toHaveCount(0);

  await finance.getByRole('button', { name: 'Amallar' }).first().click();
  await finance.getByRole('button', { name: "Guruh a'zolari" }).click();
  await finance.getByRole('dialog').getByRole('button', { name: 'Guruhdan chiqish' }).click();
  await finance.getByRole('dialog').last().getByRole('button', { name: 'Guruhdan chiqish' }).click();
  await expect(finance).toHaveURL(/\/chat$/);
  await expect(finance.getByRole('link', { name: new RegExp(name) })).toHaveCount(0);
});
