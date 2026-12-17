import { api } from '@/api/client';
import { send } from '@/api/query';
import { launch } from '@/telegram';
import { stored } from '@/ui/storage';
import { createStore } from '@/ui/store';

/** What Tizm does with this device: it is installed here, and it shows notifications. */

// Telegram has its own window and its own messages.
const isOurs = import.meta.env.PROD && !launch && 'serviceWorker' in navigator;

// --- an icon among the other applications ---------------------------------

type InstallEvent = Event & { prompt: () => Promise<unknown> };
export const installEvent = createStore<InstallEvent | null>(null);

export const isApple =
  /iPhone|iPad/.test(navigator.userAgent) ||
  (navigator.userAgent.includes('Macintosh') && navigator.maxTouchPoints > 1);
export const isInstalled = matchMedia('(display-mode: standalone)').matches;

/** The browser offers it once, long before anybody has found the button. */
export function watchInstall() {
  addEventListener('beforeinstallprompt', (event) => {
    event.preventDefault();
    installEvent.set(event as InstallEvent);
  });
  addEventListener('appinstalled', () => installEvent.set(null));
}

export async function install() {
  await installEvent.get()?.prompt();
  installEvent.set(null); // it works only once
}

// --- notifications --------------------------------------------------------

const TOLD = 'tizm.push'; // whose notifications the server sends here

export const canNotify = isOurs && 'PushManager' in window && 'Notification' in window;

export async function subscriptionHere(): Promise<PushSubscription | null> {
  const registration = canNotify ? await navigator.serviceWorker.getRegistration() : null;
  return (await registration?.pushManager.getSubscription()) ?? null;
}

async function tell(subscription: PushSubscription, userId: string) {
  const { endpoint, keys } = subscription.toJSON();
  const body = { endpoint: endpoint ?? '', p256dh: keys?.p256dh ?? '', auth: keys?.auth ?? '' };
  await send(api.PUT('/push-devices', { body }));
  stored.set(TOLD, `${userId} ${endpoint}`);
}

// Some networks do not let the browser reach its push service, and it waits for ever.
const PATIENCE = 20_000;

export async function notify(
  key: string,
  userId: string,
): Promise<'done' | 'denied' | 'unreachable'> {
  if ((await Notification.requestPermission()) !== 'granted') return 'denied';
  const { pushManager } = await navigator.serviceWorker.ready;
  // It may have been made with another key, and then nothing would arrive.
  await (await pushManager.getSubscription())?.unsubscribe();
  const options = { userVisibleOnly: true, applicationServerKey: key };
  const subscription = await Promise.race([
    pushManager.subscribe(options).catch(() => null),
    new Promise<null>((resolve) => setTimeout(() => resolve(null), PATIENCE)),
  ]);
  if (!subscription) return 'unreachable';
  await tell(subscription, userId);
  return 'done';
}

export async function stopNotifying() {
  const subscription = await subscriptionHere();
  if (!subscription) return;
  const { endpoint } = subscription;
  stored.set(TOLD, null);
  await subscription.unsubscribe();
  await send(api.DELETE('/push-devices', { body: { endpoint } }));
}

/** Once for every start: somebody else may have logged in, or the address has changed. */
export async function startDevice(userId: string) {
  if (!isOurs) return;
  try {
    await navigator.serviceWorker.register('/sw.js');
    const subscription = await subscriptionHere();
    if (subscription && stored.get(TOLD) !== `${userId} ${subscription.endpoint}`)
      await tell(subscription, userId);
  } catch {
    // Tizm works without it as well.
  }
}
