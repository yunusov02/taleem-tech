import { expect, test } from 'vitest';
import { joined, piecesOf } from './text';

const OURS = 'https://tizm.qtest.uz';

test('addresses in a message', () => {
  expect(piecesOf('Salom', OURS)).toEqual([{ text: 'Salom' }]);
  expect(piecesOf('Mana (https://example.com/a?b=1). Ko‘ring', OURS)).toEqual([
    { text: 'Mana (' },
    { text: 'https://example.com/a?b=1', href: 'https://example.com/a?b=1', isOurs: false },
    { text: '). Ko‘ring' },
  ]);
  expect(piecesOf(`${OURS}/students/1`, OURS)[0]?.href).toBe('/students/1');
  // Another site that only begins like ours.
  expect(piecesOf(`${OURS}.evil.com/x`, OURS)[0]?.isOurs).toBe(false);
  expect(piecesOf('javascript:alert(1)', OURS)).toEqual([{ text: 'javascript:alert(1)' }]);
});

test('earlier messages stay when new ones come', () => {
  const rows = (...numbers: number[]) => numbers.map((number) => ({ number }));
  expect(joined(rows(1, 2, 3), rows(3, 4))).toEqual(rows(1, 2, 3, 4));
  expect(joined(rows(1, 2), rows(3, 4))).toEqual(rows(1, 2, 3, 4));
  // Some have been missed: the page begins anew.
  expect(joined(rows(1, 2), rows(5, 6))).toEqual(rows(5, 6));
  expect(joined(rows(1, 2), [])).toEqual(rows(1, 2));
});
