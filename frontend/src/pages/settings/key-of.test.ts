import { expect, test } from 'vitest';
import { keyOf } from './key-of';

test('a key is made from the label', () => {
  expect(keyOf("Ota-onasi ishi (bo'lsa)", [])).toBe('ota_onasi_ishi_bolsa');
  expect(keyOf('2-telefon', [])).toBe('telefon');
});

test('a key is not used twice', () => {
  expect(keyOf('Maktab', ['maktab', 'maktab_2'])).toBe('maktab_3');
});

test('a Cyrillic label still has a key', () => {
  expect(keyOf('Школа', ['field'])).toBe('field_2');
});
