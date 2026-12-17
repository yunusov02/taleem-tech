import { queryOptions, useQuery } from '@tanstack/react-query';
import { createContext, useContext } from 'react';
import { api, setCsrfToken, type Schema } from './client';
import { forget } from '@/offline/memory';
import { launch } from '@/telegram';
import { ME, queryClient } from './query';
import { signIn } from './telegram';

export type Me = Schema['Me'];
export type Permission = Schema['Permission'];

/** `null`: nobody is logged in. */
export const sessionQuery = queryOptions({
  queryKey: ME,
  queryFn: async (): Promise<Me | null> => {
    if (launch) await signIn();
    const { data, error, response } = await api.GET('/auth/me');
    if (response.status === 401) return null;
    if (!data) throw error;
    setCsrfToken(data.csrf_token);
    return data;
  },
  staleTime: 5 * 60_000,
});

export function useSession() {
  return useQuery(sessionQuery);
}

/** After another person, centre or role has come in, nothing old may stay. */
export async function startSession(): Promise<void> {
  forget('all');
  await queryClient.resetQueries();
}

export const MeContext = createContext<Me | null>(null);

export function useMe(): Me {
  const me = useContext(MeContext);
  if (!me) throw new Error('Only for pages behind the login');
  return me;
}

/** One of them is enough, as in `can(...)` on the server. */
export type Needs = Permission | readonly Permission[];

export function useCan() {
  const { permissions } = useMe();
  return (needs: Needs) => [needs].flat().some((permission) => permissions.includes(permission));
}
