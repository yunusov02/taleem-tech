import { expect, test } from 'vitest';
import { divide, sumOf } from './divide';

const amounts = (...given: Parameters<typeof divide>) =>
  divide(...given).map(({ amount }) => amount);
const days = (...given: Parameters<typeof divide>) =>
  divide(...given).map(({ due_on }) => due_on);

test('the parts are round, and together they are the debt', () => {
  expect(amounts('600000', 3, '2026-12-20', 'month')).toEqual(['200000', '200000', '200000']);
  expect(amounts('550000', 3, '2026-12-20', 'month')).toEqual(['184000', '184000', '182000']);
  expect(amounts('1500', 4, '2026-12-20', 'month')).toEqual(['375', '375', '375', '375']);
  expect(amounts('92307.5', 2, '2026-12-20', 'month')).toEqual(['47000', '45307.5']);
  for (const amount of ['999', '12345', '700001', '92307.5'])
    for (let count = 1; count <= 12; count++) {
      const parts = divide(amount, count, '2026-12-20', 'week');
      expect(sumOf(parts)).toBeCloseTo(Number(amount), 2);
      expect(parts.every((part) => Number(part.amount) > 0)).toBe(true);
    }
});

test('the end of a short month', () => {
  expect(days('3', 3, '2026-12-31', 'month')).toEqual([
    '2026-12-31',
    '2027-01-31',
    '2027-02-28',
  ]);
  expect(days('3', 3, '2026-12-20', 'two_weeks')).toEqual([
    '2026-12-20',
    '2027-01-03',
    '2027-01-17',
  ]);
});

test('nothing to divide', () => {
  expect(divide('', 3, '2026-12-20', 'month')).toEqual([]);
  expect(divide('600000', 3, '', 'month')).toEqual([]);
});
