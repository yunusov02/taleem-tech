import createFetchClient from 'openapi-fetch';
import createQueryClient from 'openapi-react-query';
import type { components, paths } from './schema';

export type Schema = components['schemas'];
export type ErrorBody = Schema['ErrorBody'];

let csrfToken = '';

export function setCsrfToken(token: string) {
  csrfToken = token;
}

export const api = createFetchClient<paths>({ baseUrl: '/api/v1' });

api.use({
  onRequest({ request }) {
    // The server changes nothing for a cookie without this header.
    if (request.method !== 'GET') request.headers.set('X-CSRF-Token', csrfToken);
  },
});

/** The same client as React hooks. */
export const $api = createQueryClient(api);
