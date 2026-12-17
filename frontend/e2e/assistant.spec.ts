import { createHash, randomUUID } from 'node:crypto';
import { expect, test } from '@playwright/test';

const BACK = 'http://localhost:43199/callback';

test('a program is let in, reads, and is turned away', async ({ page, request }) => {
  const name = `Claude ${randomUUID().slice(0, 8)}`;
  const registered = await request.post('/oauth/register', {
    data: { client_name: name, redirect_uris: [BACK] },
  });
  const { client_id } = (await registered.json()) as { client_id: string };
  const verifier = randomUUID() + randomUUID();
  const asked = new URLSearchParams({
    client_id,
    redirect_uri: BACK,
    code_challenge: createHash('sha256').update(verifier).digest('base64url'),
    code_challenge_method: 'S256',
    response_type: 'code',
    state: 'its-own-mark',
  });

  // Nobody is logged in: the question waits behind the login.
  await page.goto(`/connect?${asked}`);
  await expect(page).toHaveURL(/login/);
  const button = page.getByRole('button', { name: 'Parol bilan kirish' });
  const field = page.getByLabel('Login yoki telefon raqami');
  await expect(button.or(field)).toBeVisible();
  if (await button.isVisible()) await button.click();
  await field.fill('demo');
  await page.getByLabel('Parol', { exact: true }).fill('password');
  await page.getByRole('button', { name: 'Kirish', exact: true }).click();
  await expect(page.getByRole('heading', { name })).toBeVisible();
  await expect(page.getByText('Demo Akademiya')).toBeVisible();

  let cameBack = '';
  await page.route(`${BACK}*`, (route) => {
    cameBack = route.request().url();
    return route.fulfill({ status: 204 });
  });
  await page.getByRole('button', { name: 'Ruxsat berish' }).click();
  await expect(page.getByRole('heading', { name: 'Ruxsat berildi' })).toBeVisible();
  await expect.poll(() => cameBack).toContain('state=its-own-mark');

  const form = {
    grant_type: 'authorization_code',
    client_id,
    code: new URL(cameBack).searchParams.get('code')!,
    code_verifier: verifier,
    redirect_uri: BACK,
  };
  const { access_token } = await (await request.post('/oauth/token', { form })).json();
  const ask = () =>
    request.post('/mcp', {
      headers: { Authorization: `Bearer ${access_token}`, 'MCP-Protocol-Version': '2025-11-25' },
      data: { jsonrpc: '2.0', id: 1, method: 'tools/call', params: { name: 'debtors' } },
    });
  const told = (await (await ask()).json()).result;
  expect(told.isError).toBe(false);
  expect(JSON.parse(told.content[0].text).total).toBeGreaterThan(0);

  await page.goto('/assistant?tab=log');
  await expect(page.getByText(name).first()).toBeVisible();
  await page.goto('/assistant?tab=programs');
  const row = page.getByRole('row', { name });
  await row.getByRole('button', { name: 'Uzish' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Uzish' }).click();
  await expect(row).toBeHidden();
  expect((await ask()).status()).toBe(401);
});
