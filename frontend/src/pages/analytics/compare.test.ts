import { expect, test } from 'vitest';
import { judge } from './compare';

const row = { low: 70, middle: 80, high: 90 };

test('what is better depends on the figure', () => {
  expect(judge({ ...row, name: 'attendance', own: '95' })).toBe('better');
  expect(judge({ ...row, name: 'attendance', own: '60' })).toBe('worse');
  expect(judge({ ...row, name: 'attendance', own: '90' })).toBe('usual');
  expect(judge({ ...row, name: 'left', own: '95' })).toBe('worse');
  expect(judge({ ...row, name: 'left', own: '5' })).toBe('better');
  expect(judge({ ...row, name: 'per_student', own: '95' })).toBe(null);
  expect(judge({ ...row, name: 'leads', own: null })).toBe(null);
});
