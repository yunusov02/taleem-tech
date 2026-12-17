import { expect, test, type Page } from '@playwright/test';

const isPhone = () => test.info().project.name === 'phone';

async function login(page: Page, name: string) {
  // The pictures come from OpenStreetMap: tests do not ask it for anything.
  await page.route('https://tile.openstreetmap.org/**', (route) => route.abort());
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

test('a home is marked with the consent of a parent and erased again', async ({ page }) => {
  await login(page, 'demo');
  await page.goto('/map');
  await expect(page.getByRole('region', { name: 'Xarita' })).toContainText('Chilonzor');
  await expect(page.getByText('Xarita rasmi yuklanmadi')).toBeVisible();

  // The two projects run side by side: each takes a student of its own.
  const rows = page.locator('tbody tr');
  await rows
    .nth(isPhone() ? 1 : 0)
    .getByRole('link')
    .click();
  const sheet = page.locator('section', {
    has: page.getByRole('heading', { name: 'Yashash joyi' }),
  });
  await sheet.getByRole('button', { name: "Nuqtani o'chirish" }).click();
  await page.getByRole('dialog').getByRole('button', { name: "Nuqtani o'chirish" }).click();
  await expect(sheet.getByText('qaytarib olingan')).toBeVisible();

  await sheet.getByRole('button', { name: 'Belgilash' }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByLabel('Joy', { exact: true }).fill('Chilonzor');
  await expect(dialog.getByText("ko'rinishida bo'lsin")).toBeVisible();
  await dialog.locator('.map').click({ position: { x: 60, y: 60 } });
  await expect(dialog.getByLabel('Joy', { exact: true })).toHaveValue(/^41\.\d{5}, 69\.\d{5}$/);
  await dialog.getByRole('checkbox').check({ force: true });
  await dialog.getByRole('button', { name: 'Saqlash' }).click();
  await expect(sheet.getByText(/\((ota-onasi|o'quvchining o'zi)\)/)).toBeVisible();
});

test('the office sees only how many live where', async ({ page }) => {
  await login(page, 'demo-admin');
  await page.goto('/map');
  await expect(
    page.getByText("Aniq uylarni faqat ruxsati bor xodimlar ko'radi."),
  ).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Eng uzoqda yashaydiganlar' })).toBeHidden();
});
