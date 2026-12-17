import { beforeEach, expect, test, vi } from 'vitest';

const box = new Map<string, string>();
vi.stubGlobal(
  'localStorage',
  new Proxy(
    {
      getItem: (name: string) => box.get(name) ?? null,
      setItem: (name: string, value: string) => void box.set(name, value),
      removeItem: (name: string) => void box.delete(name),
    },
    { ownKeys: () => [...box.keys()], getOwnPropertyDescriptor: () => ({ enumerable: true, configurable: true }) },
  ),
);
const { connection, forget, rememberingFetch } = await import('./memory');

const LESSON = '/lessons/0198b1de-0000-7000-8000-000000000001';
const ask = async (path: string, init?: RequestInit) =>
  (await rememberingFetch(new Request(`http://tizm/api/v1${path}`, init))).json();
const answer = (body: unknown, status = 200) =>
  vi.stubGlobal('fetch', async () => new Response(JSON.stringify(body), { status }));
const unplug = () =>
  vi.stubGlobal('fetch', async () => {
    throw new TypeError('Failed to fetch');
  });

beforeEach(() => {
  box.clear();
  vi.useRealTimers();
});

test('a lesson opens without internet, and says how old it is', async () => {
  vi.useFakeTimers({ now: 1_000_000, toFake: ['Date'] });
  answer({ id: 1 });
  await ask(LESSON);
  expect(connection.get().isLost).toBe(false);

  vi.setSystemTime(2_000_000);
  unplug();
  expect(await ask(LESSON)).toEqual({ id: 1 });
  expect(connection.get()).toEqual({ isLost: true, since: 1_000_000 });

  answer({ id: 2 });
  expect(await ask(LESSON)).toEqual({ id: 2 });
  expect(connection.get().isLost).toBe(false);
});

test('only what a teacher needs is kept', async () => {
  answer({});
  for (const path of ['/payments?limit=50', '/students/1', '/timetable/calendar?day_from=2026-12-14&day_to=2026-12-20'])
    await ask(path);
  await ask(LESSON + '/attendance', { method: 'PUT', body: '{}' });
  expect(box.size).toBe(0);
  await ask('/timetable/calendar?day_from=2026-12-17&day_to=2026-12-17&branch_id=1');
  expect(box.size).toBe(1);
});

test('what is not kept fails as before', async () => {
  unplug();
  await expect(ask('/payments')).rejects.toThrow('Failed to fetch');
  await expect(ask(LESSON)).rejects.toThrow();
});

test('the CSRF token is not kept', async () => {
  answer({ user: 1, csrf_token: 'secret' });
  await ask('/auth/me');
  expect([...box.values()].join()).not.toContain('secret');
  unplug();
  expect(await ask('/auth/me')).toEqual({ user: 1, csrf_token: '' });
});

test('nothing stays after the session has ended', async () => {
  answer({});
  await ask(LESSON);
  answer({ code: 'unauthorized' }, 401);
  await ask('/auth/me');
  expect(box.size).toBe(0);
});

test('old answers are forgotten', async () => {
  vi.useFakeTimers({ now: 0, toFake: ['Date'] });
  answer({});
  await ask(LESSON);
  vi.setSystemTime(37 * 60 * 60_000);
  unplug();
  await expect(ask(LESSON)).rejects.toThrow();
  forget('old');
  expect(box.size).toBe(0);
});

test('a server that is being restarted is like no internet', async () => {
  answer({ id: 1 });
  await ask(LESSON);
  answer('Bad gateway', 502);
  expect(await ask(LESSON)).toEqual({ id: 1 });
});
