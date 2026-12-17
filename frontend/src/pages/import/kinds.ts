import type { Schema } from '@/api/client';
import type { Permission } from '@/api/me';

export type Kind = Schema['ImportKind'];

/** In the order in which a new centre loads them. `to`: where the result is seen. */
export const KINDS: { kind: Kind; needs: Permission; to: string }[] = [
  { kind: 'teachers', needs: 'accounts.manage', to: '/staff' },
  { kind: 'groups', needs: 'groups.manage', to: '/groups' },
  { kind: 'students', needs: 'students.manage', to: '/students' },
  { kind: 'payments', needs: 'finance.manage', to: '/payments' },
  { kind: 'leads', needs: 'leads.manage', to: '/leads' },
];

export const IMPORT_NEEDS = KINDS.map(({ needs }) => needs);
