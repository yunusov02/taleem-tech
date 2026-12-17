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

test('the menu of a director is in groups', async ({ page }) => {
  await enter(page, 'demo');
  if (test.info().project.name === 'phone') {
    await page.getByRole('button', { name: 'Menyu' }).click();
    const menu = page.getByRole('dialog');
    await expect(menu.getByRole('heading', { name: 'Moliya' })).toBeVisible();
    await menu.getByRole('link', { name: 'Lidlar' }).click();
    await expect(page).toHaveURL(/\/leads/);
    await expect(menu).toBeHidden();
    return;
  }
  const menu = page.getByRole('navigation', { name: 'Asosiy menyu' });
  const link = (name: string) => menu.getByRole('link', { name });
  await expect(link('Bugun')).toBeVisible();
  await expect(link('Lidlar')).toBeHidden();
  await menu.getByRole('button', { name: 'CRM' }).click();
  await link('Lidlar').click();
  await expect(page).toHaveURL(/\/leads/);

  // Whoever comes to a page in another way finds its group open.
  await page.goto('/debtors');
  await expect(link('Qarzdorlar')).toHaveAttribute('aria-current', 'page');
  await expect(link('Lidlar')).toBeVisible(); // it was opened by hand, so it stays
  await menu.getByRole('button', { name: 'CRM' }).click();
  await page.reload();
  await expect(link('Qarzdorlar')).toBeVisible();
  await expect(link('Lidlar')).toBeHidden();
});

test('the short menu of a teacher has no groups', async ({ page }) => {
  await enter(page, 'demo-ustoz1');
  const isPhone = test.info().project.name === 'phone';
  if (isPhone) await page.getByRole('button', { name: 'Menyu' }).click();
  const menu = isPhone ? page.getByRole('dialog') : page.locator('.sidebar');
  await expect(menu.getByRole('link', { name: 'Darslar' })).toBeVisible();
  await expect(menu.getByRole('button', { name: "O'quv jarayoni" })).toHaveCount(0);
  await expect(menu.getByRole('heading', { name: "O'quv jarayoni" })).toHaveCount(0);
});
