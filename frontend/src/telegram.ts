import { storedInTab } from '@/ui/storage';

const LAUNCH = 'tizm.telegram';

function read(): string | null {
  // Telegram opens the page with #tgWebAppData=... The address changes later, and the
  // page may be loaded anew.
  const hash = globalThis.location?.hash.slice(1) ?? '';
  const given = new URLSearchParams(hash).get('tgWebAppData');
  if (given) storedInTab.set(LAUNCH, given);
  return given ?? storedInTab.get(LAUNCH);
}

/** Who has opened the Mini App, signed by Telegram. `null`: an ordinary browser. */
export const launch = read();

/** The language of Telegram, until the person chooses another one. */
export function launchLanguage(): 'uz' | 'ru' {
  try {
    const user = JSON.parse(new URLSearchParams(launch ?? '').get('user') ?? '{}') as {
      language_code?: string;
    };
    return user.language_code?.startsWith('ru') ? 'ru' : 'uz';
  } catch {
    return 'uz';
  }
}
