import { MutationCache, QueryCache, QueryClient } from '@tanstack/react-query';
import { hasCode, isErrorBody } from './problem';

const SERVER_IS_DOWN = ['internal_error', 'session_store_down'] as const;

export const ME = ['me'];

function onError(error: unknown) {
  // The session has ended: the layout shows the login page.
  if (hasCode(error, 'unauthorized')) queryClient.setQueryData(ME, null);
}

export const queryClient = new QueryClient({
  queryCache: new QueryCache({ onError }),
  mutationCache: new MutationCache({ onError }),
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      // Without internet some answers are remembered, so they are asked for anyway.
      networkMode: 'always',
      refetchOnReconnect: true,
      // "Not found" stays "not found", however often it is asked.
      retry: (count, error) =>
        count < 2 && (!isErrorBody(error) || hasCode(error, ...SERVER_IS_DOWN)),
    },
  },
});

type Answer<Data> = { data?: Data; error?: unknown; response: Response };

/**
 * Sends a change and refreshes what is on the screen. One change moves many numbers
 * (a payment: the balance, the debtors, the cash book), so nothing is picked by hand.
 */
export async function send<Data>(
  request: Promise<Answer<Data>>,
  { isLeaving = false } = {},
): Promise<Data> {
  const { data, error, response } = await request;
  if (!response.ok) {
    onError(error);
    if (hasCode(error, 'csrf')) await queryClient.invalidateQueries({ queryKey: ME });
    throw error;
  }
  await queryClient.invalidateQueries({
    predicate: ({ queryKey }) => queryKey[0] !== ME[0],
    // The page of something that has just been deleted must not ask for it again.
    refetchType: isLeaving ? 'none' : 'active',
  });
  return data as Data;
}
