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

// A red square: the smallest picture that the server takes.
const PICTURE = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFBQIAX8jx0gAAAABJRU5ErkJggg==',
  'base64',
);

test('a page is written, looked at, published and read', async ({ page, browser }) => {
  test.skip(isPhone(), 'A centre has one page, and the two projects run side by side');
  await login(page, 'kichik-marketing');
  await page.goto('/site');
  const headline = `Robototexnika ${Math.floor(Math.random() * 1e6)}`;
  await page.getByLabel('Bosh sarlavha').fill(headline);
  await page.getByRole('radio', { name: 'Yashil' }).check({ force: true });
  const block = page.locator('.site-blocks > li', { hasText: "O'qituvchilar" });
  await block.getByRole('checkbox').uncheck();
  await block.getByRole('checkbox').check(); // what is switched on opens as well
  // What an earlier run has left.
  const remove = block.getByRole('button', { name: 'Olib tashlash' });
  while (await remove.count()) await remove.first().click();
  await block.getByRole('button', { name: "Qo'shish" }).click();
  await block.getByPlaceholder('Ismi').fill('Otabek aka');
  await block.locator('input[type=file]').setInputFiles({
    name: 'otabek.png',
    mimeType: 'image/png',
    buffer: PICTURE,
  });
  await expect(block.locator('.site-picture img')).toBeVisible();

  const preview = page.frameLocator('.site-preview iframe');
  await expect(preview.getByRole('heading', { name: headline })).toBeVisible();
  await expect(preview.getByRole('heading', { name: 'Otabek aka' })).toBeVisible();

  await page.getByLabel('Sayt hammaga ochiq').check();
  await page.getByRole('button', { name: 'Saqlash' }).first().click();
  await expect(page.getByText("Saqlandi, saytda ko'rinib turibdi")).toBeVisible();
  await expect(page.getByText("Saqlanmagan o'zgarishlar bor")).toBeHidden();

  // A stranger without an account.
  const stranger = await (await browser.newContext()).newPage();
  await stranger.goto('/c/kichik-markaz');
  await expect(stranger.getByRole('heading', { level: 1 })).toHaveText(headline);
  const photo = stranger.locator('.people img');
  await photo.scrollIntoViewIfNeeded();
  await expect
    .poll(() => photo.evaluate((image: HTMLImageElement) => image.naturalWidth))
    .toBeGreaterThan(0);
});

test('a parent leaves a number and the office sees it', async ({ page, browser }) => {
  const stranger = await (await browser.newContext()).newPage();
  await stranger.goto('/c/demo-akademiya');
  await stranger.getByRole('link', { name: 'Ariza qoldirish' }).click();
  await stranger.getByLabel('Ismingiz').fill('N');
  await stranger.getByLabel('Telefon raqamingiz').fill('123');
  await stranger.getByRole('button', { name: 'Yuborish' }).click();
  await expect(stranger.getByText('Raqamni tekshiring')).toBeVisible();

  const name = `Nodira ${Math.floor(Math.random() * 1e7)}`;
  const phone = `90${Math.floor(1e6 + Math.random() * 9e6)}`;
  await stranger.getByLabel('Ismingiz').fill(name);
  await stranger.getByLabel('Telefon raqamingiz').fill(phone);
  await stranger.getByLabel('Qaysi kurs').selectOption({ label: 'Matematika' });
  await stranger.getByRole('button', { name: 'Yuborish' }).click();
  await expect(stranger.getByText('Arizangiz qabul qilindi')).toBeVisible();

  await login(page, 'demo-admin');
  await page.goto(`/leads?view=list&q=${encodeURIComponent(name)}`);
  await expect(page.getByText(name).first()).toBeVisible();
});
