import { expect, test } from 'vitest';
import { parsePlace, placeText } from './place';

test('reads what people copy from other maps', () => {
  const tashkent = { latitude: 41.3111, longitude: 69.2797 };
  for (const text of [
    '41.3111, 69.2797',
    ' 41.3111,69.2797 ',
    '41.3111 69.2797',
    '41.3111; 69.2797',
  ])
    expect(parsePlace(text)).toEqual(tashkent);
  expect(parsePlace('-33.9, 18')).toEqual({ latitude: -33.9, longitude: 18 });
});

test('anything else is not a place', () => {
  for (const text of [
    '',
    '41.3111',
    '91, 69',
    '41, 181',
    'Chilonzor, 5',
    '41.3, 69.2, 12',
    '41,3111 69,2797',
  ])
    expect(parsePlace(text)).toBeNull();
});

test('writes it so that it can be read again', () => {
  const place = { latitude: 41.311, longitude: 69.279712345 };
  expect(placeText(place)).toBe('41.31100, 69.27971');
  expect(parsePlace(placeText(place))).toEqual({ latitude: 41.311, longitude: 69.27971 });
});
