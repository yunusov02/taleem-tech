import { expect, test } from '@playwright/test';
import { CANNOT_PLAY, NEEDS, open, share, staff } from './telegram-app';

test.skip(CANNOT_PLAY, NEEDS);

// The two projects run side by side, and a number belongs to one account only.
const isPhone = () => test.info().project.name === 'phone';

test('a parent opens Tizm in Telegram', async ({ page, request }) => {
  const id = isPhone() ? 9001 : 9002;
  const call = await staff(request);
  const { items } = await call('GET', '/students?debtors=true&status=active');
  // Other tests add students too: those are theirs.
  let student;
  for (const { id: studentId } of isPhone() ? items : items.toReversed()) {
    student = await call('GET', `/students/${studentId}`);
    if (student.guardians.length && student.first_name !== 'Sinov') break;
  }
  await share(request, id, student.guardians[0].phone_number);

  await open(page, id);
  await expect(page).toHaveURL(/\/family/);
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
  // A mother of two sees one child at a time.
  await page.goto(`/family?student=${student.id}`);
  await expect(page.getByText("To'lanishi kerak")).toBeVisible();
  for (const name of ['Yaqin darslar', 'Davomat', "To'lovlar va hisob"])
    await expect(page.getByRole('heading', { name })).toBeVisible();

  await page.reload(); // the address has no data of Telegram any more
  await expect(page.getByRole('heading', { name: 'Yaqin darslar' })).toBeVisible();
});

test('a teacher works in Telegram without a password', async ({ page, request }) => {
  const id = isPhone() ? 9003 : 9004;
  const call = await staff(request);
  const { items } = await call('GET', '/staff?limit=100');
  const username = isPhone() ? 'demo-ustoz1' : 'demo-ustoz2';
  const teacher = items.find((row: { username: string }) => row.username === username);
  await share(request, id, teacher.phone_number);

  await open(page, id);
  await expect(page).toHaveURL(/\/today$/);
  await page.goto('/lessons');
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Darslar');
});

test('a stranger is told what to do', async ({ page }) => {
  await open(page, 9999);
  await expect(page.getByText('Avval telefon raqamingizni yuboring')).toBeVisible();
});
