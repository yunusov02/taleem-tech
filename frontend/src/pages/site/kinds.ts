import type { Schema } from '@/api/client';
import type { Key } from '@/i18n';

export type Site = Omit<Schema['SiteRead'], 'link'>;
export type Block = Site['blocks'][number];
export type Item = NonNullable<Block['items']>[number];
export type Kind = Block['kind'];
export const MOST_ITEMS = 12;

export type Parts = {
  title: Key;
  text?: Key;
  /** Width and height it is made small to, twice as big as it is shown. */
  picture?: { width: number; height: number };
  /** Words and photos of people need their consent. */
  isPersonal?: boolean;
};

/** What one line of a block consists of. A block that is not here has no lines. */
export const LINES: Partial<Record<Kind, Parts>> = {
  numbers: { title: 'site.number', text: 'site.numberText' },
  teachers: {
    title: 'site.teacher',
    text: 'site.teacherText',
    picture: { width: 480, height: 600 },
    isPersonal: true,
  },
  results: {
    title: 'site.result',
    text: 'site.resultText',
    picture: { width: 480, height: 600 },
    isPersonal: true,
  },
  reviews: { title: 'site.reviewer', text: 'site.review', isPersonal: true },
  gallery: {
    title: 'site.photoText',
    picture: { width: 800, height: 800 },
    isPersonal: true,
  },
  questions: { title: 'site.question', text: 'site.answer' },
};

export const COVER = { width: 1000, height: 750 };

/** Moves one element of a list, and returns a new list. */
export function moved<Row>(rows: Row[], from: number, to: number): Row[] {
  const next = [...rows];
  const [row] = next.splice(from, 1);
  if (row !== undefined) next.splice(to, 0, row);
  return next;
}
