import { readFile } from 'node:fs/promises';
import { expect, test, type Page } from '@playwright/test';

/** With a bot the page asks for a phone number first. */
async function openPasswordForm(page: Page) {
  await page.goto('/login');
  const withPassword = page.getByRole('button', { name: 'Parol bilan kirish' });
  const field = page.getByLabel('Login yoki telefon raqami');
  await expect(withPassword.or(field)).toBeVisible();
  if (await withPassword.isVisible()) await withPassword.click();
}

async function login(page: Page, name: string) {
  await openPasswordForm(page);
  await page.getByLabel('Login yoki telefon raqami').fill(name);
  await page.getByLabel('Parol').fill('password');
  await page.getByRole('button', { name: 'Kirish', exact: true }).click();
  await expect(page).toHaveURL(/\/today$/);
}

function todayInTashkent(): string {
  const days = [
    'Yakshanba',
    'Dushanba',
    'Seshanba',
    'Chorshanba',
    'Payshanba',
    'Juma',
    'Shanba',
  ];
  const now = new Date(new Date().toLocaleString('en-US', { timeZone: 'Asia/Tashkent' }));
  return days[now.getDay()] ?? '';
}

/** What an administrator does with every new student, from the first call to the money. */
test('lead, student, group, attendance, payment', async ({ page }) => {
  test.slow(); // a whole working day, while the other tests keep the API busy
  const digits = String(Math.floor(Math.random() * 1e7)).padStart(7, '0');
  const group = `Sinov ${digits}`;
  const student = `Zuhra Sinova${digits}`;
  const dialog = page.getByRole('dialog');
  await login(page, 'demo-admin');

  await test.step('a group with a lesson today', async () => {
    await page.goto('/groups');
    await page.getByRole('button', { name: 'Yangi guruh' }).click();
    await dialog.getByLabel('Kurs').selectOption('Ingliz tili');
    await dialog.getByLabel('Guruh nomi').fill(group);
    await dialog.getByLabel('Filial').selectOption('Markaziy');
    await dialog.getByRole('checkbox', { name: todayInTashkent() }).check({ force: true });
    await dialog.getByLabel('Boshlanadi').fill('07:00');
    await dialog.getByLabel('Tugaydi').fill('08:00');
    await dialog.getByRole('button', { name: 'Yangi guruh' }).click();
    await expect(page.getByRole('heading', { name: group })).toBeVisible();
  });

  await test.step('somebody calls', async () => {
    await page.goto('/leads');
    await page.getByRole('button', { name: 'Yangi lid' }).click();
    await dialog.getByLabel('Telefon').fill(`90${digits}`);
    await dialog.getByLabel('Ismi').fill(student);
    await dialog.getByLabel('Manba').selectOption("O'zi kelgan");
    await dialog.getByLabel('Filial').selectOption('Markaziy');
    await dialog.getByRole('button', { name: "Qo'shish" }).click();
    await expect(page.getByText("Lid qo'shildi")).toBeVisible();
  });

  await test.step('the lead becomes a student of the group', async () => {
    await page.getByRole('link', { name: student }).first().click();
    await page.getByRole('button', { name: "O'quvchiga aylantirish" }).click();
    await dialog.getByLabel("Guruhga qo'shish").selectOption(group);
    await dialog.getByRole('button', { name: "O'quvchiga aylantirish" }).click();
    await expect(page.getByText("Lid o'quvchiga aylandi")).toBeVisible();
    await page.getByRole('link', { name: "O'quvchi kartochkasi" }).click();
    await expect(page).toHaveURL(/\/students\//);
  });
  const card = page.url();

  await test.step('the student came to the lesson', async () => {
    await page.goto('/lessons');
    await page.getByRole('link', { name: group }).click();
    await page.getByRole('button', { name: 'Hammasi keldi' }).click();
    await page.getByLabel(`${student}: baho`).selectOption('5');
    await page.getByRole('button', { name: 'Davomatni saqlash' }).click();
    await expect(page.getByText('Davomat saqlandi')).toBeVisible();
    await page.getByRole('button', { name: 'Navbatdagisi: Present Simple' }).click();
    await expect(page.getByText('Mavzu saqlandi')).toBeVisible();
    await page.getByRole('button', { name: 'Vazifa berish' }).click();
    await dialog.getByLabel('Nima qilish kerak').fill('12-mashq');
    await dialog.getByRole('button', { name: 'Vazifa berish' }).click();
    await expect(page.getByText('12-mashq')).toBeVisible();
    await page.goto(card);
    await expect(page.getByText(/^−[\d\s]+so'm$/).first()).toBeVisible(); // the lesson costs
  });

  await test.step('an exam', async () => {
    await page.goto('/groups');
    await page.getByRole('link', { name: group }).click();
    await page.getByRole('button', { name: 'Imtihonlar' }).click();
    await page.getByRole('button', { name: "Imtihon qo'shish" }).click();
    await dialog.getByRole('radio', { name: 'IELTS' }).check({ force: true });
    await dialog.getByLabel('Nomi').fill('Mock');
    await dialog.getByRole('button', { name: "Imtihon qo'shish" }).click();
    for (const [part, band] of [
      ['Tinglash', '6.5'],
      ["O'qish", '6.5'],
      ['Yozish', '5'],
      ['Gapirish', '7'],
    ])
      await page.getByLabel(`${student}: ${part}`).fill(band!);
    await page.getByRole('button', { name: 'Natijalarni saqlash' }).click();
    await expect(page.locator('output').getByText('6.5')).toBeVisible();
    await page.goto(`${card}?tab=progress`);
    await expect(page.getByText("O'rtacha baho 5")).toBeVisible();
    await expect(page.getByRole('link', { name: 'Mock' })).toBeVisible();
  });

  await test.step('the student pays', async () => {
    await page.goto('/payments');
    await page.getByRole('button', { name: "To'lov qabul qilish" }).click();
    await dialog.getByLabel("O'quvchi").fill(student);
    await dialog.getByRole('option', { name: student }).click();
    await dialog.getByLabel("Summa, so'm").fill('600000');
    await dialog.getByRole('button', { name: "To'lov qabul qilish" }).click();
    await expect(page.getByText(/600\s000 so'm qabul qilindi/)).toBeVisible();
    await expect(page.getByRole('button', { name: student })).toBeVisible();
  });
});

test('a teacher sees only their own work', async ({ page }) => {
  await login(page, 'demo-ustoz1');
  await page.goto('/groups');
  await expect(page.getByRole('link', { name: /Ingliz tili/ }).first()).toBeVisible();
  await expect(page.getByRole('link', { name: /Matematika/ })).toHaveCount(0);
  await page.goto('/payments');
  await expect(page.getByText('Bu sahifa sizning rolingizga ochiq emas.')).toBeVisible();
});

test('a visitor finds the application form and the login page', async ({ page }) => {
  await page.goto('/');
  for (const name of ['Malika', 'Jasur', 'Dilnoza', 'Sardor', 'Madina'])
    await page.getByRole('button', { name }).click();
  await expect(page.getByText('Bugungi davomat tayyor')).toBeVisible();
  await page.getByRole('link', { name: 'Ariza qoldirish' }).click();
  await expect(page.getByLabel('Markaz nomi')).toBeInViewport();
  await page.getByRole('link', { name: 'Kirish' }).first().click();
  await expect(page).toHaveURL(/\/login$/);
});

/** The template goes to the computer and comes back: the server reads its own file. */
test('a file from Excel is checked before anything is written', async ({ page }) => {
  await login(page, 'demo-admin');
  await page.goto('/import?kind=students');
  const download = page.waitForEvent('download');
  await page.getByRole('link', { name: 'Shablonni yuklab olish' }).click();
  const template = await (await download).path();
  await page.getByLabel('Excel fayl').setInputFiles({
    name: 'oquvchilar.xlsx',
    mimeType: 'application/octet-stream',
    buffer: await readFile(template),
  });
  await expect(page.getByText("Faylda to'ldirilgan qator yo'q.")).toBeVisible();
  await expect(page.getByRole('button', { name: 'Yuklash', exact: true })).toHaveCount(0);
});

test('the director writes the text of a message', async ({ page }) => {
  await login(page, 'demo');
  await page.goto('/settings?tab=messages');
  const dialog = page.getByRole('dialog');
  const absence = page.getByRole('listitem').filter({ hasText: 'Darsga kelmadi' });
  await absence.getByRole('button', { name: "Matnni o'zgartirish" }).click();

  await dialog.getByLabel('Matni').fill("Hurmatli {ota}, {student} darsga kelmadi.");
  await dialog.getByRole('button', { name: 'Saqlash' }).click();
  await expect(dialog.getByText(/ma'lumot yo'q: \{ota\}/)).toBeVisible();

  await dialog.getByLabel('Matni').fill('{student} bugun {group} darsida yo\'q edi.');
  await expect(dialog.getByText("Ali Valiyev bugun Ingliz tili A1 darsida yo'q edi.")).toBeVisible();
  await dialog.getByRole('button', { name: 'Odatiy matnni qaytarish' }).click();
  await dialog.getByRole('button', { name: 'Saqlash' }).click();
  await expect(page.getByText('Saqlandi')).toBeVisible();
});

test('a lead comes through the link of an advertisement', async ({ page, browser }) => {
  const digits = String(Math.floor(Math.random() * 1e7)).padStart(7, '0');
  const dialog = page.getByRole('dialog');
  await login(page, 'demo-marketing');
  await page.goto('/campaigns');
  await page.getByRole('button', { name: 'Yangi reklama' }).click();
  await dialog.getByLabel('Nomi').fill(`Reklama ${digits}`);
  await dialog.getByLabel('Qayerda chiqadi').selectOption('Instagram');
  await dialog.getByLabel('Filial').selectOption('Markaziy');
  await dialog.getByRole('button', { name: "Qo'shish" }).click();
  const link = await dialog.getByLabel('Ariza sahifasi').inputValue();

  // Somebody else, on their own phone.
  const visitor = await (await browser.newContext()).newPage();
  await visitor.goto(new URL(link).pathname);
  await expect(visitor.getByRole('heading', { level: 1 })).toHaveText('Demo Akademiya');
  await visitor.getByLabel('Ismingiz').fill(`Nodira ${digits}`);
  await visitor.getByLabel('Telefon').fill(`93${digits}`);
  await visitor.getByRole('button', { name: 'Yozilish' }).click();
  await expect(visitor.getByText('Raqamingiz yuborildi')).toBeVisible();

  await dialog.getByRole('link', { name: "Lidlarni ko'rish" }).click();
  await page.getByRole('link', { name: `Nodira ${digits}` }).click();
  await expect(page.getByText(`Reklama ${digits}`)).toBeVisible();
});

test('a code from Telegram is asked for', async ({ page }) => {
  test.skip(!process.env.TELEGRAM_BOT_NAME, 'Only with a bot');
  await page.goto('/login');
  // Nobody has this number, so nothing is sent anywhere. The page does not tell.
  const number = `99 ${String(Math.random()).slice(2, 9)}`;
  await page.getByLabel('Telefon raqamingiz').fill(number);
  await page.getByRole('button', { name: 'Kod olish' }).click();
  await expect(page.getByText("kod uning Telegram'iga boradi")).toBeVisible();
  await expect(page.getByRole('link', { name: `@${process.env.TELEGRAM_BOT_NAME}` })).toBeVisible();
  await page.getByLabel("Telegram'dan kelgan kod").fill('123 456');
  await page.getByRole('button', { name: 'Kirish', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText("Kod noto'g'ri yoki eskirgan");
});
