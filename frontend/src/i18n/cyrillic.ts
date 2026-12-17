/**
 * Uzbek Latin to Uzbek Cyrillic. The alphabets match letter by letter, so the second
 * spelling is made from the first one instead of being a third dictionary.
 */

const PAIRS: [string, string][] = [
  ["yo'", 'йў'],
  ["o'", 'ў'],
  ["g'", 'ғ'],
  ['sh', 'ш'],
  ['ch', 'ч'],
  ['ya', 'я'],
  ['yo', 'ё'],
  ['yu', 'ю'],
  ['ye', 'е'],
  ["'", 'ъ'],
];
const LETTERS: Record<string, string> = Object.fromEntries(
  Array.from('abdefghijklmnopqrstuvxyz', (letter, index) => [
    letter,
    'абдефгҳижклмнопқрстувхйз'[index] ?? letter,
  ]),
);

// Borrowed words are written as in Russian. The ending of the word is kept.
const BORROWED: [RegExp, string][] = [
  [/yanvar/gi, 'январь'],
  [/fevral/gi, 'февраль'],
  [/aprel/gi, 'апрель'],
  [/iyun/gi, 'июнь'],
  [/iyul/gi, 'июль'],
  [/sentabr/gi, 'сентябрь'],
  [/oktabr/gi, 'октябрь'],
  [/noyabr/gi, 'ноябрь'],
  [/dekabr/gi, 'декабрь'],
  [/kompyuter/gi, 'компьютер'],
  [/tsiya/gi, 'ция'],
];

// Names and placeholders stay as they are.
const KEPT =
  /(\{\w+\}|\b(?:Tizm|qtest|tizm\.qtest\.uz|CRM|SMS|Excel|Payme|Click|Uzum|Instagram|Facebook|Telegram)\b)/;

function likeOriginal(original: string, cyrillic: string): string {
  const first = original.charAt(0);
  return first !== first.toLowerCase()
    ? cyrillic.charAt(0).toUpperCase() + cyrillic.slice(1)
    : cyrillic;
}

function convert(text: string): string {
  let rest = text;
  for (const [word, cyrillic] of BORROWED) {
    rest = rest.replace(word, (found) => likeOriginal(found, cyrillic));
  }
  let result = '';
  while (rest) {
    const lower = rest.toLowerCase();
    const pair = PAIRS.find(([latin]) => lower.startsWith(latin));
    if (pair) {
      result += likeOriginal(rest, pair[1]);
      rest = rest.slice(pair[0].length);
      continue;
    }
    const letter = lower.charAt(0);
    // "e" at the beginning of a word or after a vowel: "elektr", "poema".
    const isOpen = letter === 'e' && !/[бвгғджзйклмнпқрстфхҳчшъьц]$/i.test(result);
    result += likeOriginal(rest, isOpen ? 'э' : (LETTERS[letter] ?? rest.charAt(0)));
    rest = rest.slice(1);
  }
  return result;
}

export function toCyrillic(text: string): string {
  return text
    .replace(/[ʻʼ‘’`]/g, "'")
    .split(KEPT)
    .map((part, index) => (index % 2 ? part : convert(part)))
    .join('');
}
