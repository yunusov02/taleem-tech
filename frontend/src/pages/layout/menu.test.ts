import { expect, test } from 'vitest';
import { groupsFor, isAt, MENU, PHONE_FIRST } from './menu';

const only = (...paths: string[]) => groupsFor(({ to }) => paths.includes(to));
const everything = MENU.flatMap(({ items }) => items.map(({ to }) => to));

test('whoever sees much gets headings', () => {
  const groups = groupsFor(() => true);
  expect(groups.map(({ text }) => !!text)).toEqual([false, ...Array(6).fill(true)]);
  expect(new Set(everything).size).toBe(everything.length);
  expect(everything).toEqual(expect.arrayContaining(PHONE_FIRST));
});

test('a short list stays a list', () => {
  const groups = only('/today', '/lessons', '/groups', '/my-pay');
  expect(groups).toHaveLength(1);
  expect(groups[0]?.text).toBeUndefined();
  expect(groups[0]?.items.map(({ to }) => to)).toEqual([
    '/today',
    '/groups',
    '/lessons',
    '/my-pay',
  ]);
});

test('one item needs no heading, and an empty group is not there', () => {
  const groups = groupsFor(({ to }) => !/^\/(import|settings|staff|hiring|pay|my-)/.test(to));
  expect(groups.map(({ id }) => id)).toEqual(['first', 'crm', 'study', 'money', 'insight']);
  expect(groups[0]?.items.map(({ to }) => to)).toEqual(['/today', '/chat', '/branches']);
});

test('the page of a student is in the group of students', () => {
  const item = { to: '/pay' } as Parameters<ReturnType<typeof isAt>>[0];
  expect(isAt('/pay/5')(item)).toBe(true);
  expect(isAt('/payments')(item)).toBe(false);
});
