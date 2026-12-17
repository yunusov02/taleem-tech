import { Eye } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router';
import { $api, api, type Schema } from '@/api/client';
import { useCan, useMe } from '@/api/me';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { formatDate, formatNumber, localDay } from '@/i18n/format';
import { Button } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import { ChoiceField, FormBody, orNull, TextAreaField, useForm } from '@/ui/form';
import { ask, toast, useAction } from '@/ui/overlays';
import { Facts, Load, Sheet } from '@/ui/page';

type Observation = Schema['ObservationRead'];
type Scores = Schema['ObservationScores'];

const CRITERIA: (keyof Scores)[] = [
  'preparation',
  'explanation',
  'engagement',
  'atmosphere',
  'timing',
  'result',
];
const FROM_1_TO_5 = ['1', '2', '3', '4', '5'].map((value) => ({ value, label: value }));

export function ObservationList({
  items,
  isShort,
  isReading,
}: {
  items: Observation[];
  /** On the page of a lesson: which lesson it is, is known. */
  isShort?: boolean;
  /** Teachers read what is written about them. */
  isReading?: boolean;
}) {
  const [opened, setOpened] = useState<string | null>(null);
  const shown = items.find(({ id }) => id === opened);
  return (
    <>
      <ul className="plain-list">
        {items.map((row) => (
          <li key={row.id}>
            <button type="button" className="link" onClick={() => setOpened(row.id)}>
              {isShort
                ? row.observer.name
                : `${row.lesson.group.name}, ${formatDate(localDay(row.lesson.starts_at))}`}
            </button>
            <small>
              {isShort
                ? t('observation.average', { value: formatNumber(row.average) })
                : t('observation.averageBy', {
                    value: formatNumber(row.average),
                    name: row.observer.name,
                  })}
            </small>
          </li>
        ))}
      </ul>
      {shown && (
        <ObservationDialog
          observation={shown}
          isReading={isReading}
          onClose={() => setOpened(null)}
        />
      )}
    </>
  );
}

/** What has been said about the lessons of one person, on their card. */
export function StaffObservations({ staffId }: { staffId: string }) {
  const params = { query: { staff_id: staffId, limit: 10 } };
  const query = $api.useQuery('get', '/observations', { params });
  return (
    <Load query={query}>
      {({ items }) =>
        items.length > 0 && (
          <Sheet title={t('observation.all')}>
            <ObservationList items={items} />
          </Sheet>
        )
      }
    </Load>
  );
}

/** On the page of a lesson: who has been there, and a form for those who are. */
export function LessonObservations({ lesson }: { lesson: Schema['LessonDetail'] }) {
  const canManage = useCan()('staff.manage');
  const { membership_id } = useMe();
  const [isWriting, setWriting] = useState(false);
  const params = { query: { lesson_id: lesson.id, limit: 10 } };
  const query = $api.useQuery('get', '/observations', { params });
  const items = query.data?.items ?? [];
  const teacher = lesson.substitute_teacher ?? lesson.teacher;
  const canWrite =
    canManage &&
    !!teacher &&
    teacher.id !== membership_id &&
    lesson.status !== 'cancelled' &&
    Date.parse(lesson.starts_at) < Date.now() &&
    !items.some(({ observer }) => observer.id === membership_id);
  if (!items.length && !canWrite) return null;
  return (
    <Sheet
      title={t('observation.all')}
      actions={
        canWrite && (
          <Button size="small" icon={Eye} onClick={() => setWriting(true)}>
            {t('observation.write')}
          </Button>
        )
      }
    >
      {items.length ? (
        <ObservationList items={items} isShort />
      ) : (
        <p className="muted">{t('observation.none')}</p>
      )}
      {isWriting && teacher && (
        <ObservationForm
          lessonId={lesson.id}
          name={teacher.name}
          onClose={() => setWriting(false)}
        />
      )}
    </Sheet>
  );
}

function ObservationDialog({
  observation,
  isReading,
  onClose,
}: {
  observation: Observation;
  isReading?: boolean;
  onClose: () => void;
}) {
  const can = useCan();
  const { run } = useAction();
  const [isEditing, setEditing] = useState(false);
  const { lesson, member, observer, scores, good, advice } = observation;
  const isAuthor = observer.id === useMe().membership_id && can('staff.manage') && !isReading;
  const params = { path: { observation_id: observation.id } };

  async function remove() {
    const isSure = await ask({
      title: t('observation.deleteSure'),
      action: t('action.delete'),
      isDangerous: true,
    });
    if (!isSure) return;
    const isDone = await run(
      () => send(api.DELETE('/observations/{observation_id}', { params })),
      t('common.deleted'),
    );
    if (isDone) onClose();
  }

  if (isEditing)
    return (
      <ObservationForm
        observation={observation}
        name={member.name}
        onClose={() => setEditing(false)}
      />
    );
  return (
    <Dialog
      title={t('observation.average', { value: formatNumber(observation.average) })}
      onClose={onClose}
    >
      <p>
        {can('groups.read') ? (
          <Link to={`/lessons/${lesson.id}`}>{lesson.group.name}</Link>
        ) : (
          lesson.group.name
        )}
        , {formatDate(localDay(lesson.starts_at))}. {member.name}.{' '}
        {t('observation.by', { name: observer.name })}
      </p>
      <div className="facts-in-two">
        <Facts
          rows={CRITERIA.map((name) => [
            t(`observation.${name}`),
            t('observation.of5', { value: scores[name] ?? 0 }),
          ])}
        />
      </div>
      {good && (
        <div>
          <h3>{t('observation.good')}</h3>
          <p className="long-text">{good}</p>
        </div>
      )}
      {advice && (
        <div>
          <h3>{t('observation.advice')}</h3>
          <p className="long-text">{advice}</p>
        </div>
      )}
      {isAuthor && (
        <div className="form-actions">
          <Button variant="quiet" onClick={remove}>
            {t('action.delete')}
          </Button>
          <Button onClick={() => setEditing(true)}>{t('action.edit')}</Button>
        </div>
      )}
    </Dialog>
  );
}

function ObservationForm({
  lessonId,
  observation,
  name,
  onClose,
}: {
  lessonId?: string;
  observation?: Observation;
  name: string;
  onClose: () => void;
}) {
  const start = Object.fromEntries(
    CRITERIA.map((criterion) => [criterion, String(observation?.scores[criterion] ?? '')]),
  ) as Record<keyof Scores, string>;
  const form = useForm(
    { ...start, good: observation?.good ?? '', advice: observation?.advice ?? '' },
    async ({ good, advice, ...values }) => {
      const scores = Object.fromEntries(
        CRITERIA.map((criterion) => [criterion, Number(values[criterion])]),
      ) as Scores;
      const body = { scores, good: orNull(good), advice: orNull(advice) };
      await send(
        observation
          ? api.PATCH('/observations/{observation_id}', {
              params: { path: { observation_id: observation.id } },
              body,
            })
          : api.POST('/observations', { body: { ...body, lesson_id: lessonId ?? '' } }),
      );
      toast(t('common.saved'));
      onClose();
    },
  );
  return (
    <Dialog title={t('observation.of', { name })} onClose={onClose}>
      <p>{t('observation.text')}</p>
      <FormBody form={form} action={t('action.save')} onCancel={onClose}>
        <div className="scores">
          {CRITERIA.map((criterion) => (
            <ChoiceField
              key={criterion}
              form={form}
              name={criterion}
              label={t(`observation.${criterion}`)}
              options={FROM_1_TO_5}
              isRequired
            />
          ))}
        </div>
        <TextAreaField form={form} name="good" label={t('observation.good')} isOptional />
        <TextAreaField form={form} name="advice" label={t('observation.advice')} isOptional />
      </FormBody>
    </Dialog>
  );
}
