import { expect, test } from 'vitest';
import { scaleTop } from './chart';

test('the top of the scale is a round number that nothing sticks out of', () => {
  expect(scaleTop(0)).toBe(1_000_000);
  expect(scaleTop(876_923)).toBe(1_000_000);
  expect(scaleTop(35_573_615)).toBe(40_000_000);
  expect(scaleTop(40_000_000)).toBe(40_000_000);
  expect(scaleTop(61_000_000)).toBe(80_000_000);
});
