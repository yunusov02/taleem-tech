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

type Bridge = { postEvent: (name: string, data: string) => void };

/** Opens a page outside of the Mini App. `false`: Telegram is not here to do it. */
export function openOutside(url: string): boolean {
  const bridge = (globalThis as { TelegramWebviewProxy?: Bridge }).TelegramWebviewProxy;
  bridge?.postEvent('web_app_open_link', JSON.stringify({ url }));
  return Boolean(bridge);
}

/** Asks whom to send the link to. */
export function shareInTelegram(url: string, text: string): void {
  const path = `/share/url?${new URLSearchParams({ url, text })}`.replaceAll('+', '%20');
  const bridge = (globalThis as { TelegramWebviewProxy?: Bridge }).TelegramWebviewProxy;
  if (bridge) bridge.postEvent('web_app_open_tg_link', JSON.stringify({ path_full: path }));
  else window.open(`https://t.me${path}`, '_blank', 'noreferrer');
}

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
