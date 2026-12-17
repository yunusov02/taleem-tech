import { randomUUID } from 'node:crypto';
import { expect, test } from '@playwright/test';

test('a key is made, opens the API and stops working', async ({ page, request }) => {
  const name = `Sayt ${randomUUID().slice(0, 8)}`;
  await page.goto('/login');
  const button = page.getByRole('button', { name: 'Parol bilan kirish' });
  const field = page.getByLabel('Login yoki telefon raqami');
  await expect(button.or(field)).toBeVisible();
  if (await button.isVisible()) await button.click();
  await field.fill('demo');
  await page.getByLabel('Parol', { exact: true }).fill('password');
  await page.getByRole('button', { name: 'Kirish', exact: true }).click();
  await expect(page).not.toHaveURL(/login/);

  await page.goto('/settings?tab=api');
  await page.getByRole('button', { name: 'Yangi kalit' }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByLabel('Nomi').fill(name);
  await dialog.getByRole('checkbox', { name: 'Lid yuborish' }).check({ force: true });
  await dialog.getByRole('button', { name: 'Kalit yaratish' }).click();
  const key = await dialog.getByLabel('Kalit', { exact: true }).inputValue();
  expect(key).toMatch(/^tizm_/);
  await dialog.getByRole('button', { name: 'Nusxalab oldim' }).click();

  const headers = { Authorization: `Bearer ${key}` };
  const digits = String(Math.floor(Math.random() * 1e7)).padStart(7, '0');
  const lead = { name: 'Saytdan', phone_number: `90${digits}` };
  const sent = await request.post('/api/open/v1/leads', { headers, data: lead });
  expect(sent.status()).toBe(201);
  expect((await request.get('/api/open/v1/students', { headers })).status()).toBe(403);

  const row = page.getByRole('row').filter({ hasText: name });
  await row.getByRole('button', { name: "Kalitni o'chirish" }).click();
  await page.getByRole('dialog').getByRole('button', { name: "Kalitni o'chirish" }).click();
  await expect(page.getByText("Kalit o'chirildi")).toBeVisible();
  await expect(row).toHaveCount(0);
  expect((await request.get('/api/open/v1/me', { headers })).status()).toBe(401);
});
