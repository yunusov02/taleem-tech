import { launchLanguage } from '@/telegram';
import { stored } from '@/ui/storage';
import { uz } from './uz';

/** Every text of the interface. `ru` must have the same keys, or it does not compile. */
export type Key = keyof typeof uz;
export type Messages = Record<Key, string>;
export type Language = 'uz' | 'uz-Cyrl' | 'ru';

export const LANGUAGES: Record<Language, string> = {
  uz: "O'zbekcha",
  'uz-Cyrl': 'Ўзбекча',
  ru: 'Русский',
};

const STORED = 'tizm.language';

function readLanguage(): Language {
  const chosen = stored.get(STORED);
  return chosen && chosen in LANGUAGES ? (chosen as Language) : launchLanguage();
}

export const language = readLanguage();
/** Excel and PDF files are made by the server, in two languages. */
export const fileLanguage = language === 'ru' ? 'ru' : 'uz';
let messages: Messages = uz;

/** Runs once, before anything is drawn. */
export async function loadLanguage(): Promise<void> {
  document.documentElement.lang = language;
  if (language === 'ru') {
    messages = (await import('./ru')).ru;
  } else if (language === 'uz-Cyrl') {
    const { toCyrillic } = await import('./cyrillic');
    messages = Object.fromEntries(
      Object.entries(uz).map(([key, text]) => [key, toCyrillic(text)]),
    ) as Messages;
  }
}

/** The page is drawn anew, so texts can be plain function calls everywhere. */
export function setLanguage(next: Language): void {
  stored.set(STORED, next);
  location.reload();
}

const plural = new Intl.PluralRules(language === 'ru' ? 'ru' : 'en');
const FORMS = { one: 0, few: 1, many: 2, zero: 2, two: 1, other: 2 };

/**
 * `{name}` is replaced. "{count} ученик|{count} ученика|{count} учеников" has a form
 * for every kind of number; Uzbek needs only one.
 */
export function t(key: Key, params: Record<string, string | number> = {}): string {
  let text = messages[key] ?? key;
  if (text.includes('|')) {
    const forms = text.split('|');
    text = forms[FORMS[plural.select(Number(params.count))]] ?? forms.at(-1) ?? text;
  }
  return text.replace(/\{(\w+)\}/g, (_, name: string) => String(params[name] ?? ''));
}
