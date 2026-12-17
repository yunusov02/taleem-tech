import { expect, test } from 'vitest';
import { readMarkdown, readSpans } from './markdown';

const text = (value: string) => [{ kind: 'text', text: value }];

test('bold and pages of Tizm', () => {
  expect(readSpans('Jami **5 ta**: [Qarzdorlar](/debtors?branch=1).')).toEqual([
    { kind: 'text', text: 'Jami ' },
    { kind: 'bold', text: '5 ta' },
    { kind: 'text', text: ': ' },
    { kind: 'link', text: 'Qarzdorlar', to: '/debtors?branch=1' },
    { kind: 'text', text: '.' },
  ]);
});

test('no way out of Tizm', () => {
  for (const address of [
    'https://thief.example/?q=1',
    '//thief.example',
    '/\\thief.example',
    'javascript:alert%281%29',
    '/%09/thief.example',
  ])
    expect(readSpans(`[bosing](${address})`)).toEqual(text('bosing'));
  // A picture would be loaded without anybody pressing anything.
  expect(readSpans('![x](https://thief.example/a.png)')).toEqual([
    { kind: 'text', text: '!' },
    { kind: 'text', text: 'x' },
  ]);
  expect(readSpans('<img src=x onerror=alert(1)>')).toEqual(
    text('<img src=x onerror=alert(1)>'),
  );
});

test('paragraphs and lists', () => {
  expect(readMarkdown('Bir\nikki\n\nuch\n- a\n\n- b\n  davomi\n1. c')).toEqual([
    { kind: 'paragraph', lines: [text('Bir'), text('ikki')] },
    { kind: 'paragraph', lines: [text('uch')] },
    {
      kind: 'list',
      isNumbered: false,
      items: [text('a'), [...text('b'), ...text(' '), ...text('davomi')]],
    },
    { kind: 'list', isNumbered: true, items: [text('c')] },
  ]);
});

test('a table', () => {
  expect(readMarkdown('| Ism | Qarz |\n|---|---:|\n| Ali | 5 |\n| Vali |\n\nTamom')).toEqual([
    {
      kind: 'table',
      head: [text('Ism'), text('Qarz')],
      rows: [
        [text('Ali'), text('5')],
        [text('Vali'), []],
      ],
    },
    { kind: 'paragraph', lines: [text('Tamom')] },
  ]);
});

test('a table that is still being written', () => {
  expect(readMarkdown('| Ism | Qa')).toEqual([
    { kind: 'paragraph', lines: [text('| Ism | Qa')] },
  ]);
});

test('a sum is not torn apart', () => {
  expect(readMarkdown("Jami 1 250 000 so'm, 12 ta")).toEqual([
    { kind: 'paragraph', lines: [text("Jami 1\u00a0250\u00a0000\u00a0so'm, 12 ta")] },
  ]);
});

test('a heading is a bold line', () => {
  expect(readMarkdown('## Natija\nYaxshi')).toEqual([
    { kind: 'paragraph', lines: [[{ kind: 'bold', text: 'Natija' }]] },
    { kind: 'paragraph', lines: [text('Yaxshi')] },
  ]);
});
