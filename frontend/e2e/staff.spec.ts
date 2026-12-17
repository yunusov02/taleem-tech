import { expect, test, type Page } from '@playwright/test';

// The two projects run side by side: each has people and days of its own.
const isPhone = () => test.info().project.name === 'phone';
const unique = () => String(Math.floor(Math.random() * 1e7)).padStart(7, '0');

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

const dayOf = (days: number) =>
  new Date(Date.now() + days * 86_400_000).toISOString().slice(0, 10);

test('somebody answers a vacancy and is hired', async ({ page, browser }) => {
  const number = unique();
  const title = `Ustoz ${number}`;
  await login(page, 'demo');
  await page.goto('/hiring?tab=vacancies');
  await page.getByRole('button', { name: 'Yangi vakansiya' }).click();
  await page.getByLabel('Kim kerak').fill(title);
  await page.getByLabel('Talablar va sharoitlar').fill('IELTS 7.0');
  await page.getByRole('button', { name: "Qo'shish", exact: true }).click();
  const link = await page.getByLabel('Ariza havolasi').inputValue();

  // A stranger opens the link on their own phone.
  const stranger = await browser.newPage();
  await stranger.goto(new URL(link).pathname);
  await expect(stranger.getByRole('heading', { name: title })).toBeVisible();
  await stranger.getByLabel('Ism va familiya').fill(`Nomzod Sinov${number}`);
  await stranger.getByLabel('Telefon').fill(`97${number}`);
  await stranger.getByLabel("O'zingiz haqingizda").fill('Uch yil tajriba');
  await stranger.getByRole('button', { name: 'Ariza yuborish' }).click();
  await expect(stranger.getByText('Arizangiz yuborildi')).toBeVisible();
  await stranger.close();

  await page.goto(`/hiring?q=${number}`);
  await page.getByRole('button', { name: `Nomzod Sinov${number}` }).click();
  await expect(page.getByLabel("O'zi haqida")).toHaveValue('Uch yil tajriba');
  await page.getByRole('button', { name: 'Ishga olish', exact: true }).click();
  await page.getByRole('checkbox', { name: "O'qituvchi" }).check({ force: true });
  await page.getByRole('button', { name: "Qo'shish", exact: true }).click();
  await expect(page).toHaveURL(/\/staff\//);
  await expect(page.getByRole('heading', { name: `Nomzod Sinov${number}` })).toBeVisible();

  await page.goto(`/hiring?q=${number}`);
  await expect(page.getByText('Ishga olindi').last()).toBeVisible();
});

test('a teacher asks for leave and somebody gives the lessons', async ({ page, browser }) => {
  const [first, last] = isPhone() ? [10, 13] : [17, 20];
  const reason = `Safar ${unique()}`;
  const teacher = await browser.newPage();
  await login(teacher, 'demo-ustoz3');
  await teacher.goto('/my-work');
  await expect(teacher.getByText("O'tilgan darslar")).toBeVisible();
  await teacher.getByRole('button', { name: "Ta'til so'rash" }).click();
  await teacher.getByLabel('Birinchi kun').fill(dayOf(first));
  await teacher.getByLabel('Oxirgi kun').fill(dayOf(last));
  await teacher.getByLabel('Sababi').fill(reason);
  await teacher.getByRole('button', { name: "So'rov yuborish" }).click();
  await expect(teacher.getByText("So'rov yuborildi")).toBeVisible();
  await teacher.close();

  await login(page, 'demo');
  await page.goto('/staff?tab=leaves');
  const dialog = page.getByRole('dialog');
  const until = dayOf(last).split('-').toReversed().join('.');
  await page.getByRole('row', { name: until }).getByRole('button').click();
  await expect(dialog.getByText(reason)).toBeVisible();
  await dialog.getByRole('button', { name: 'Tasdiqlash' }).click();
  await expect(page.getByText('Tasdiqlandi')).toBeVisible();
  await dialog.getByLabel("Darslarni kim o'tadi").selectOption({ index: 1 });
  await dialog.getByRole('button', { name: "O'rinbosar qo'yish" }).click();
  await expect(page.getByText(/ta darsga (o'rinbosar )?qo'yildi/)).toBeVisible();

  // So that the test can be run again on these days.
  await dialog.getByRole('button', { name: "O'chirish" }).click();
  await page.getByRole('button', { name: "O'chirish" }).last().click();
  await expect(page.getByRole('row', { name: until })).toBeHidden();
});
