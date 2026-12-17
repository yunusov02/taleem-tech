import { stored } from '@/ui/storage';
import { api, type Schema } from './client';

export type Brand = Schema['Brand'];
export type Colour = Schema['SiteColour'];

const STORED = 'tizm.brand';
const PATIENCE = 4000;

let here: Brand | null = null;

/** The centre whose own address this is. Nothing: it is the address of Tizm. */
export const brand = () => here;

export const pageTitle = (title: string) => `${title} — ${here?.name ?? 'Tizm'}`;

const THEMES: Record<Colour, string> = {
  blue: '#3264de',
  green: '#1c7a4a',
  violet: '#6d3fc4',
  orange: '#b4540a',
  red: '#b3263a',
  ink: '#1b2540',
};

/** The rest is in base.css. */
export function paint(colour: Colour = here?.colour ?? 'blue'): void {
  document.documentElement.dataset.colour = colour;
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', THEMES[colour]);
}

async function ask(): Promise<void> {
  const { data } = await api.GET('/brand', { signal: AbortSignal.timeout(PATIENCE) });
  if (data === undefined) return;
  here = data;
  stored.set(STORED, JSON.stringify(data));
}

/**
 * Runs once, before anything is drawn. Only the first visit waits for the answer. Our own
 * address never becomes the address of a centre, so there it is not asked for again.
 */
export async function loadBrand(): Promise<void> {
  const kept = stored.get(STORED);
  if (kept === 'null') return;
  const asking = ask().catch(() => undefined); // without internet Tizm opens as well
  try {
    here = kept ? (JSON.parse(kept) as Brand) : null;
  } catch {
    here = null;
  }
  if (!here) await asking;
  paint();
}
