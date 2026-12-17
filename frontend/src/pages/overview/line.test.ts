import { expect, test } from 'vitest';
import { changeOf, placeOf, pointsOf } from './line';

test('a line goes from the left edge and never leaves the box', () => {
  expect(pointsOf([0, 50, 200], 5, 200)).toBe('0,100 25,75 50,0');
  expect(placeOf(4, 5)).toBe(100);
  expect(placeOf(0, 1)).toBe(0);
});

test('change is counted from the month before', () => {
  expect(changeOf(120, 100)).toBe(20);
  expect(changeOf(75, 100)).toBe(-25);
  expect(changeOf(100, 0)).toBeNull();
});
