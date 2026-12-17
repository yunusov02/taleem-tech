import { Check, RotateCcw } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router';
import { $api, api, type Schema } from '@/api/client';
import { useColleagues } from '@/api/lists';
import { useCan, useMe } from '@/api/me';
import { send } from '@/api/query';
import { t, type Key } from '@/i18n';
import { formatMoment, formatPhone, instant, today } from '@/i18n/format';
import { IconButton } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import {
  ChoiceField,
  FormBody,
  orNull,
  SelectField,
  TextAreaField,
  TextField,
  toOptions,
  useForm,
} from '@/ui/form';
import { toast, useAction } from '@/ui/overlays';
import { Chip, Empty, Load, Page, Pager, Segments, Sheet, useFilters } from '@/ui/page';

type Task = Schema['TaskRead'];
const SHOWN = ['mine', 'all', 'done'] as const;

export function TasksPage() {
  const filters = useFilters();
  const { membership_id } = useMe();
  const shown = SHOWN.find((name) => name === filters.get('show')) ?? 'mine';
  const query = $api.useQuery('get', '/lead-tasks', {
    params: {
      query: {
        assigned_to_id: shown === 'mine' ? membership_id : undefined,
        is_done: shown === 'done',
        ...filters.paging,
      },
    },
  });
  return (
    <Page title={t('menu.tasks')}>
      <div className="filters">
        <Segments
          label={t('common.status')}
          value={shown}
          options={SHOWN.map((value) => ({ value, label: t(`task.show.${value}` as Key) }))}
          onChange={(show) => filters.set({ show })}
        />
      </div>
      <Sheet isFlush>
        <Load query={query}>
          {({ items, total }) =>
            items.length ? (
              <>
                <TaskList tasks={items} />
                <Pager total={total} filters={filters} />
              </>
            ) : (
              <Empty text={t('task.empty')} />
            )
          }
        </Load>
      </Sheet>
    </Page>
  );
}

export function TaskList({ tasks, isInLead }: { tasks: Task[]; isInLead?: boolean }) {
  const canManage = useCan()('leads.manage');
  const { membership_id } = useMe();
  const { run, isBusy } = useAction();
  const [finished, setFinished] = useState<Task | null>(null);
  return (
    <>
      <ul className="tasks">
        {tasks.map((task) => {
          const name = t(`taskKind.${task.kind}`);
          const isLate = !task.done_at && Date.parse(task.due_at) < Date.now();
          return (
            <li key={task.id} className={task.done_at ? 'task--done' : undefined}>
              {canManage &&
                (task.done_at ? (
                  <IconButton
                    icon={RotateCcw}
                    label={t('task.reopen')}
                    disabled={isBusy}
                    onClick={() => run(() => changeTask(task, { is_done: false }))}
                  />
                ) : (
                  <button
                    type="button"
                    className="task__check"
                    aria-label={t('task.finish', { name })}
                    title={t('task.done')}
                    onClick={() => setFinished(task)}
                  >
                    <Check aria-hidden />
                  </button>
                ))}
              <div className="task__text">
                <span>
                  <strong>{name}</strong>
                  {!isInLead && (
                    <Link to={`/leads/${task.lead.id}`}>
                      {task.lead.name ?? formatPhone(task.lead.phone_number)}
                    </Link>
                  )}
                </span>
                {task.note && <p>{task.note}</p>}
                {task.result && <p className="muted">{task.result}</p>}
                {task.lesson?.is_off && !task.done_at && (
                  <p className="debt">{t('trial.off')}</p>
                )}
                <small>
                  {formatMoment(task.due_at)}
                  {task.lesson && `, ${task.lesson.group.name}`}
                  {task.assigned_to.id !== membership_id && `, ${task.assigned_to.name}`}
                </small>
              </div>
              {isLate && <Chip tone="bad">{t('task.overdue')}</Chip>}
            </li>
          );
        })}
      </ul>
      {finished && <FinishDialog task={finished} onClose={() => setFinished(null)} />}
    </>
  );
}

function changeTask(task: Task, body: Schema['TaskUpdate']) {
  return send(
    api.PATCH('/lead-tasks/{task_id}', { params: { path: { task_id: task.id } }, body }),
  );
}

function FinishDialog({ task, onClose }: { task: Task; onClose: () => void }) {
  const form = useForm({ result: '' }, async ({ result }) => {
    await changeTask(task, { is_done: true, result: orNull(result) });
    toast(t('task.done'));
    onClose();
  });
  return (
    <Dialog title={t(`taskKind.${task.kind}`)} onClose={onClose}>
      <FormBody form={form} action={t('task.done')} onCancel={onClose}>
        <TextAreaField form={form} name="result" label={t('task.result')} isOptional />
      </FormBody>
    </Dialog>
  );
}

export function TaskDialog({ leadId, onClose }: { leadId: string; onClose: () => void }) {
  const { membership_id } = useMe();
  const colleagues = useColleagues();
  const kinds = ['call', 'message', 'meeting'] as const;
  const form = useForm(
    {
      kind: 'call' as (typeof kinds)[number],
      day: today(),
      time: '18:00',
      note: '',
      assigned_to_id: membership_id,
    },
    async ({ kind, day, time, note, assigned_to_id }) => {
      await send(
        api.POST('/leads/{lead_id}/tasks', {
          params: { path: { lead_id: leadId } },
          body: { kind, due_at: instant(day, time), note: orNull(note), assigned_to_id },
        }),
      );
      toast(t('task.added'));
      onClose();
    },
  );
  return (
    <Dialog title={t('task.add')} onClose={onClose}>
      <FormBody form={form} action={t('task.add')} onCancel={onClose}>
        <ChoiceField
          form={form}
          name="kind"
          label={t('task.kind')}
          options={kinds.map((value) => ({ value, label: t(`taskKind.${value}`) }))}
        />
        <div className="form-row">
          <TextField form={form} name="day" label={t('task.due')} type="date" />
          <TextField form={form} name="time" label={t('common.time')} type="time" />
        </div>
        <SelectField
          form={form}
          name="assigned_to_id"
          label={t('lead.assigned')}
          options={toOptions(colleagues)}
        />
        <TextAreaField form={form} name="note" label={t('common.note')} isOptional rows={2} />
      </FormBody>
    </Dialog>
  );
}
