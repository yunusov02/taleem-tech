import createFetchClient from 'openapi-fetch';
import createQueryClient from 'openapi-react-query';
import { rememberingFetch } from '@/offline/memory';
import type { components, paths } from './schema';

export type Schema = components['schemas'];
export type ErrorBody = Schema['ErrorBody'];

let csrfToken = '';

export function setCsrfToken(token: string) {
  csrfToken = token;
}

/** Only in Telegram: everywhere else the token is in a cookie that scripts cannot read. */
let tokens = { staff: '', family: '' };

export function setTokens(changes: Partial<typeof tokens>) {
  tokens = { ...tokens, ...changes };
}

export const api = createFetchClient<paths>({
  baseUrl: '/api/v1',
  fetch: rememberingFetch,
});

api.use({
  onRequest({ request, schemaPath }) {
    const token = schemaPath.startsWith('/family/') ? tokens.family : tokens.staff;
    if (token) request.headers.set('Authorization', `Bearer ${token}`);
    // The server changes nothing for a cookie without this header.
    if (request.method !== 'GET') request.headers.set('X-CSRF-Token', csrfToken);
  },
});

/** The same client as React hooks. */
export const $api = createQueryClient(api);
