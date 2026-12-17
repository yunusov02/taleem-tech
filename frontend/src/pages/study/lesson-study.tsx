import { CheckCheck, ExternalLink, Pencil, Plus, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { $api, api, type Schema } from '@/api/client';
import { useCan } from '@/api/me';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { formatDay, localDay } from '@/i18n/format';
import { Button, IconButton } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import { FormBody, orNull, TextAreaField, TextField, useForm } from '@/ui/form';
import { ask, toast, useAction } from '@/ui/overlays';
import { Load, Sheet } from '@/ui/page';

type Lesson = Schema['LessonDetail'];
type Study = Schema['LessonStudy'];
type Status = Schema['HomeworkStatus'];
const STATUSES: Status[] = ['done', 'partly', 'missed'];

function useStudy(lessonId: string) {
  return $api.useQuery('get', '/lessons/{lesson_id}/study', {
    params: { path: { lesson_id: lessonId } },
  });
}

/** A link that a teacher has typed in: it leads out of Tizm. */
export function OutLink({ href, children }: { href: string; children?: string }) {
  return (
    <a href={href} target="_blank" rel="noreferrer" className="out-link">
      <span>{children ?? href.replace(/^https?:\/\//, '')}</span>
      <ExternalLink aria-hidden />
    </a>
  );
}

// --- what the lesson is about ---------------------------------------------

export function LessonPlan({ lesson }: { lesson: Lesson }) {
  const query = useStudy(lesson.id);
  const canTeach = useCan()('attendance.mark') && lesson.status !== 'cancelled';
  return (
    <Load query={query}>
      {(study) => (
        <>
          {study.topics.length > 0 && canTeach && <Topic lesson={lesson} study={study} />}
          <GivenHomework lesson={lesson} study={study} canTeach={canTeach} />
        </>
      )}
    </Load>
  );
}

function Topic({ lesson, study }: { lesson: Lesson; study: Study }) {
  const { run, isBusy } = useAction();
  const next = study.topics.find(({ id }) => id === study.next_topic_id);

  function choose(topic_id: string | null) {
    return run(
      () =>
        send(
          api.PUT('/lessons/{lesson_id}/topic', {
            params: { path: { lesson_id: lesson.id } },
            body: { topic_id },
          }),
        ),
      t('study.topicSaved'),
    );
  }

  return (
    <Sheet title={t('lesson.topic')}>
      <div className="lesson-topic">
        <select
          aria-label={t('lesson.topic')}
          value={lesson.topic?.id ?? ''}
          disabled={isBusy}
          onChange={(event) => choose(orNull(event.target.value))}
        >
          <option value="">{t('study.noTopic')}</option>
          {/* A topic that has been taken out of the plan is still the topic. */}
          {lesson.topic && !study.topics.some(({ id }) => id === lesson.topic?.id) && (
            <option value={lesson.topic.id}>{lesson.topic.name}</option>
          )}
          {study.topics.map(({ id, name }, index) => (
            <option key={id} value={id}>
              {index + 1}. {name}
            </option>
          ))}
        </select>
        {!lesson.topic && next && (
          <Button size="small" isBusy={isBusy} onClick={() => choose(next.id)}>
            {t('study.nextTopic', { name: next.name })}
          </Button>
        )}
      </div>
    </Sheet>
  );
}

// --- homework: given here --------------------------------------------------

function GivenHomework({
  lesson,
  study: { homework },
  canTeach,
}: {
  lesson: Lesson;
  study: Study;
  canTeach: boolean;
}) {
  const [isWriting, setWriting] = useState(false);
  const { run } = useAction();
  if (!homework && !canTeach) return null;

  async function remove() {
    const isSure = await ask({
      title: t('homework.removeSure'),
      action: t('action.delete'),
      isDangerous: true,
    });
    if (isSure)
      await run(
        () =>
          send(
            api.DELETE('/lessons/{lesson_id}/homework', {
              params: { path: { lesson_id: lesson.id } },
            }),
          ),
        t('common.deleted'),
      );
  }

  return (
    <Sheet
      title={t('homework.title')}
      actions={
        canTeach &&
        (homework ? (
          <>
            <IconButton
              icon={Pencil}
              label={t('action.edit')}
              onClick={() => setWriting(true)}
            />
            <IconButton icon={Trash2} label={t('action.delete')} onClick={remove} />
          </>
        ) : (
          <Button size="small" icon={Plus} onClick={() => setWriting(true)}>
            {t('homework.give')}
          </Button>
        ))
      }
    >
      {homework ? (
        <HomeworkText homework={homework} />
      ) : (
        <p className="muted">{t('homework.none')}</p>
      )}
      {isWriting && (
        <HomeworkDialog
          lessonId={lesson.id}
          homework={homework}
          onClose={() => setWriting(false)}
        />
      )}
    </Sheet>
  );
}

export function HomeworkText({
  homework: { text, link },
}: {
  homework: { text: string; link: string | null };
}) {
  return (
    <div className="homework-text">
      <p>{text}</p>
      {link && <OutLink href={link} />}
    </div>
  );
}

function HomeworkDialog({
  lessonId,
  homework,
  onClose,
}: {
  lessonId: string;
  homework: Study['homework'];
  onClose: () => void;
}) {
  const form = useForm(
    { text: homework?.text ?? '', link: homework?.link ?? '' },
    async ({ text, link }) => {
      await send(
        api.PUT('/lessons/{lesson_id}/homework', {
          params: { path: { lesson_id: lessonId } },
          body: { text, link: orNull(link) },
        }),
      );
      toast(t(homework ? 'common.saved' : 'homework.given'));
      onClose();
    },
  );
  return (
    <Dialog title={t('homework.title')} onClose={onClose}>
      <FormBody
        form={form}
        action={t(homework ? 'action.save' : 'homework.give')}
        onCancel={onClose}
      >
        <TextAreaField form={form} name="text" label={t('homework.what')} />
        <TextField
          form={form}
          name="link"
          label={t('study.link')}
          hint={t('study.linkHint')}
          type="url"
          isOptional
        />
      </FormBody>
    </Dialog>
  );
}

// --- homework: given before, checked now ----------------------------------

export function HomeworkCheck({ lesson }: { lesson: Lesson }) {
  const check = useStudy(lesson.id).data?.check;
  const canMark = useCan()('attendance.mark') && lesson.status !== 'cancelled';
  if (!check?.rows.length) return null;
  const known = check.rows.map(({ student, status }) => `${student.id}${status}`).join();
  return <CheckForm key={known} lesson={lesson} check={check} canMark={canMark} />;
}

function CheckForm({
  lesson,
  check,
  canMark,
}: {
  lesson: Lesson;
  check: NonNullable<Study['check']>;
  canMark: boolean;
}) {
  const { run, isBusy } = useAction();
  const before = Object.fromEntries(check.rows.map((row) => [row.student.id, row.status]));
  const [marks, setMarks] = useState(before);
  const changed = check.rows.filter(({ student }) => marks[student.id] !== before[student.id]);
  const isUnmarked = check.rows.some(({ student }) => !marks[student.id]);

  function save() {
    const body = {
      marks: changed.map(({ student, note }) => ({
        student_id: student.id,
        status: marks[student.id] ?? null,
        note,
      })),
    };
    const params = { path: { lesson_id: lesson.id } };
    return run(
      () => send(api.PUT('/lessons/{lesson_id}/homework-check', { params, body })),
      t('homework.checked'),
    );
  }

  return (
    <Sheet
      isFlush
      title={t('homework.check')}
      actions={
        canMark &&
        isUnmarked && (
          <Button
            size="small"
            icon={CheckCheck}
            onClick={() =>
              setMarks((old) =>
                Object.fromEntries(
                  Object.entries(old).map(([id, status]) => [id, status ?? 'done']),
                ),
              )
            }
          >
            {t('homework.allDone')}
          </Button>
        )
      }
    >
      <div className="homework-given">
        <small>{t('homework.givenOn', { day: formatDay(localDay(check.given_at)) })}</small>
        <HomeworkText homework={check} />
      </div>
      <ul className="roster">
        {check.rows.map(({ student }) => (
          <li key={student.id}>
            <span className="roster__name">{student.name}</span>
            <div className="marks marks--three" role="radiogroup" aria-label={student.name}>
              {STATUSES.map((status) => (
                <button
                  key={status}
                  type="button"
                  role="radio"
                  aria-checked={marks[student.id] === status}
                  className={`mark mark--${status}`}
                  disabled={!canMark}
                  onClick={() =>
                    setMarks((old) => ({
                      ...old,
                      // A second click takes a mistake back.
                      [student.id]: old[student.id] === status ? null : status,
                    }))
                  }
                >
                  {t(`homework.${status}`)}
                </button>
              ))}
            </div>
          </li>
        ))}
      </ul>
      {canMark && changed.length > 0 && (
        <footer className="save-bar">
          <span className="number">{t('homework.changed', { count: changed.length })}</span>
          <Button variant="primary" isBusy={isBusy} onClick={save}>
            {t('lesson.saveMarks')}
          </Button>
        </footer>
      )}
    </Sheet>
  );
}
