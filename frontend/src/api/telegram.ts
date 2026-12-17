import { useQuery } from '@tanstack/react-query';
import { launch } from '@/telegram';
import { api, setTokens, type Schema } from './client';

type Tokens = Schema['LaunchTokens'];

let signing: Promise<Tokens> | null = null;

async function request(): Promise<Tokens> {
  const { data, error } = await api.POST('/telegram/session', {
    body: { init_data: launch ?? '-' },
  });
  if (!data) throw error;
  setTokens({ staff: data.staff ?? '', family: data.family ?? '' });
  return data;
}

/**
 * Telegram says who it is, so nobody types a password. Asked once, until the tokens are
 * no longer good (`isAgain`).
 */
export function signIn(isAgain = false): Promise<Tokens> {
  if (!signing || isAgain) {
    signing = request();
    signing.catch(() => (signing = null));
  }
  return signing;
}

export function useTelegram() {
  return useQuery({
    queryKey: ['telegram'],
    queryFn: () => signIn(),
    enabled: launch !== null,
    staleTime: Infinity,
  });
}
