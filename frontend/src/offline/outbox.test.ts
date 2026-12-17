import { expect, test } from 'vitest';
import type { Schema } from '@/api/client';
import { decide, signature, type Waiting } from './outbox';

type Row = Schema['RosterRow'];

function lesson(...rows: [string, Row['status'], (number | null)?][]): Schema['LessonDetail'] {
  const roster = rows.map(([id, status, grade = null]) => ({
    student: { id, name: id },
    status,
    note: null,
    grade,
  }));
  return { roster } as unknown as Schema['LessonDetail'];
}

const before = lesson(['a', null], ['b', null]);
const waiting = {
  marks: [
    { student_id: 'b', status: 'absent', note: '', grade: null },
    { student_id: 'a', status: 'present', note: null, grade: 5 },
  ],
  before: signature(before),
} as unknown as Waiting;

test('marks are sent if the lesson is as it was', () => {
  expect(decide(waiting, before)).toBe('send');
});

test('a new student in the group changes nothing', () => {
  expect(decide(waiting, lesson(['a', null], ['b', null], ['c', null]))).toBe('send');
});

test('they have arrived, only the answer was lost', () => {
  expect(decide(waiting, lesson(['a', 'present', 5], ['b', 'absent']))).toBe('done');
});

test('somebody else has marked the lesson', () => {
  expect(decide(waiting, lesson(['a', 'absent'], ['b', null]))).toBe('changed');
});
