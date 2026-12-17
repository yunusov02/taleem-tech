import { stored } from '@/ui/storage';
import { createStore } from '@/ui/store';

/**
 * Answers of the server that stay on this device for a day, so that a teacher can open
 * the lessons of today without internet. Only what that needs, and only until they log
 * out.
 */
const KEPT = [
  /^\/auth\/me$/,
  /^\/branches\?/,
  /^\/dashboard/,
  /^\/timetable\/calendar\?day_from=([\d-]+)&day_to=\1/,
  /^\/lessons\/[\da-f-]{36}(\/study)?$/,
];
const API = '/api/v1';
const PREFIX = 'tizm.kept.';
const TOO_OLD = 36 * 60 * 60_000;
const PATIENCE = 7000; // so long a slow connection may take when there is an old answer
const SERVER_IS_AWAY = [502, 503, 504];

type Kept = { at: number; body: string };

/** `since`: how old is what is on the screen. */
export const connection = createStore<{ isLost: boolean; since: number | null }>({
  isLost: false,
  since: null,
});

function setLost(isLost: boolean, since: number | null = null) {
  const now = connection.get();
  if (now.isLost !== isLost || (since && now.since !== since)) connection.set({ isLost, since });
}

function nameOf({ method, url }: Request): string | null {
  const { pathname, search } = new URL(url);
  const path = decodeURIComponent(pathname.replace(API, '') + search);
  return method === 'GET' && KEPT.some((rule) => rule.test(path)) ? PREFIX + path : null;
}

function recall(name: string): Kept | null {
  try {
    const kept = JSON.parse(stored.get(name) ?? 'null') as Kept | null;
    return kept && Date.now() - kept.at < TOO_OLD ? kept : null;
  } catch {
    return null;
  }
}

function keep(name: string, body: string) {
  // The CSRF token is asked for anew when there is internet again.
  if (name.endsWith('/auth/me')) body = JSON.stringify({ ...JSON.parse(body), csrf_token: '' });
  stored.set(name, JSON.stringify({ at: Date.now(), body } satisfies Kept));
}

/** Everything, or only what is too old to be shown. */
export function forget(what: 'all' | 'old') {
  for (const name of stored.names())
    if (name.startsWith(PREFIX) && (what === 'all' || !recall(name))) stored.set(name, null);
}

function inTime(answer: Promise<Response>): Promise<Response> {
  const tooLong = new Promise<never>((_, reject) =>
    setTimeout(() => reject(new TypeError('Too slow')), PATIENCE),
  );
  return Promise.race([answer, tooLong]);
}

/** `fetch` for our own API. Without internet it answers with what it remembers. */
export async function rememberingFetch(request: Request): Promise<Response> {
  const name = nameOf(request);
  const old = name ? recall(name) : null;
  try {
    const response = await (old ? inTime(fetch(request)) : fetch(request));
    if (old && SERVER_IS_AWAY.includes(response.status)) throw new TypeError('No server');
    setLost(false);
    if (name && response.ok) keep(name, await response.clone().text());
    // Somebody has logged out elsewhere: nothing of theirs stays here.
    if (name && response.status === 401) forget('all');
    return response;
  } catch (error) {
    // Anything else is a request that the page itself has called off.
    if (!(error instanceof TypeError)) throw error;
    setLost(true, old?.at);
    if (!old) throw error;
    return new Response(old.body, { headers: { 'Content-Type': 'application/json' } });
  }
}
