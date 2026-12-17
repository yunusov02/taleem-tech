import { expect, test } from 'vitest';
import type { Schema } from '@/api/client';
import { describeChange } from './changes';

const change = (values: Partial<Schema['AuditRead']>): Schema['AuditRead'] => ({
  id: '1',
  created_at: '2026-12-17T05:00:00Z',
  membership_id: null,
  staff_name: null,
  roles: '',
  action: 'update',
  entity: 'enrollment',
  entity_id: '2',
  name: null,
  old: {},
  new: {},
  names: {},
  ...values,
});

const texts = (values: Partial<Schema['AuditRead']>) =>
  describeChange(change(values)).map(({ field, text }) =>
    `${field}: ${text}`.replaceAll('\u00a0', ' '),
  );

test('values are said in words', () => {
  const after = { status: 'frozen', price: '600000.00', group_id: 'g1', created_by_id: 'm1' };
  const old = { status: 'active', price: null, group_id: 'g0' };
  expect(texts({ old, new: after, names: { g0: 'A1', g1: 'B2' } })).toEqual([
    "Holati: O'qiyapti → Muzlatilgan",
    "Narxi: bo'sh → 600 000 so'm",
    'Guruh: A1 → B2',
  ]);
});

test('something new has no past, and unknown fields are still shown', () => {
  const after = { starts_on: '2026-12-18', is_active: true, secret_field: 'x' };
  expect(texts({ action: 'create', entity: 'discount_rule', new: after })).toEqual([
    'Boshlanishi: 18.12.2026',
    'Ishlayapti: ha',
    'secret_field: x',
  ]);
});

test('what was deleted for good is read from the past', () => {
  expect(texts({ action: 'delete', entity: 'payroll_line', old: { amount: '5000.00' } })).toEqual([
    "Summa: 5 000 so'm",
  ]);
  expect(texts({ action: 'delete', new: { deleted_at: 'x' }, old: { deleted_at: null } })).toEqual(
    [],
  );
});
