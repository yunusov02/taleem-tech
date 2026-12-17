import { api, type ErrorBody, type Schema } from '@/api/client';
import { sessionQuery } from '@/api/me';
import { hasCode, isErrorBody } from '@/api/problem';
import { queryClient, send } from '@/api/query';
import { stored } from '@/ui/storage';
import { createStore } from '@/ui/store';
import { connection } from './memory';

type Mark = Schema['Mark'];
type Lesson = Schema['LessonDetail'];

/** Attendance that could not be sent. It is never lost: only its author removes it. */
export type Waiting = {
  membership: string; // who has marked it: somebody else may log in here meanwhile
  lesson: string;
  group: string;
  startsAt: string;
  savedAt: number;
  marks: Mark[];
  before: string; // what the server had when it was marked, see `signature`
  /** Why it was not accepted. `changed`: somebody has marked the lesson meanwhile. */
  problem: ErrorBody | 'changed' | null;
};

const NAME = 'tizm.outbox';

function read(): Waiting[] {
  try {
    return JSON.parse(stored.get(NAME) ?? '[]') as Waiting[];
  } catch {
    return [];
  }
}

const outbox = createStore<Waiting[]>(read());

function write(waiting: Waiting[]) {
  outbox.set(waiting);
  stored.set(NAME, waiting.length ? JSON.stringify(waiting) : null);
}

/** To compare marks: the order and the names of the students do not matter. */
export function signature(lesson: Lesson | Mark[]): string {
  const marks = Array.isArray(lesson)
    ? lesson
    : (lesson.roster ?? []).map(({ student, ...mark }) => ({ student_id: student.id, ...mark }));
  return marks
    .filter(({ status }) => status)
    .map(({ student_id, status, note, grade }) => [student_id, status, note ?? '', grade ?? ''])
    .map((mark) => JSON.stringify(mark))
    .sort()
    .join();
}

export function putAside(lesson: Lesson, marks: Mark[], membership: string) {
  const same = outbox.get().find((one) => one.lesson === lesson.id);
  write([
    ...outbox.get().filter((one) => one !== same),
    {
      membership,
      lesson: lesson.id,
      group: lesson.group.name,
      startsAt: lesson.starts_at,
      savedAt: Date.now(),
      marks,
      before: signature(lesson),
      problem: null,
    },
  ]);
}

export function remove(lessonId: string) {
  if (outbox.get().some(({ lesson }) => lesson === lessonId))
    write(outbox.get().filter(({ lesson }) => lesson !== lessonId));
}

/** What this person has marked here and the server does not have yet. */
export function useWaiting(membership: string): Waiting[] {
  return outbox.use().filter((one) => one.membership === membership);
}

/** What to do with marks, now that the server can be asked what it has. */
export function decide(waiting: Waiting, lesson: Lesson): 'send' | 'done' | 'changed' {
  const now = signature(lesson);
  if (now === signature(waiting.marks)) return 'done'; // only its answer was lost
  return now === waiting.before ? 'send' : 'changed';
}

let isBusy = false;

/** Sends what is waiting. Returns how many lessons have got there. */
export async function deliver(): Promise<number> {
  if (isBusy) return 0;
  isBusy = true;
  let sent = 0;
  try {
    // Also brings the CSRF token, and says whether this is still the same person.
    const me = await queryClient.fetchQuery({ ...sessionQuery, staleTime: 0 });
    for (const waiting of outbox.get()) {
      if (waiting.membership !== me?.membership_id || waiting.problem) continue;
      if (connection.get().isLost) break;
      const problem = await deliverOne(waiting);
      if (problem) {
        write(outbox.get().map((one) => (one === waiting ? { ...one, problem } : one)));
      } else {
        // It may have been marked once more while this was on its way.
        write(outbox.get().filter((one) => one !== waiting));
        sent += 1;
      }
    }
  } catch {
    // Still no connection, or the session has ended. They wait on.
  } finally {
    isBusy = false;
  }
  return sent;
}

/** Throws if it is worth trying again later. */
async function deliverOne(waiting: Waiting): Promise<Waiting['problem']> {
  const params = { path: { lesson_id: waiting.lesson } };
  try {
    const { data, error } = await api.GET('/lessons/{lesson_id}', { params });
    if (!data) throw error;
    const answer = decide(waiting, data);
    if (answer === 'changed') return 'changed';
    if (answer === 'send') {
      const body = { marks: waiting.marks };
      await send(api.PUT('/lessons/{lesson_id}/attendance', { params, body }));
    }
    return null;
  } catch (error) {
    const isTemporary =
      !isErrorBody(error) ||
      hasCode(error, 'unauthorized', 'csrf', 'internal_error', 'session_store_down');
    if (isTemporary) throw error;
    return error;
  }
}
