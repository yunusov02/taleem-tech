import { keepPreviousData } from '@tanstack/react-query';
import { Plus } from 'lucide-react';
import { useState } from 'react';
import { $api, api, type Schema } from '@/api/client';
import { useColleagues } from '@/api/lists';
import { useCan, useMe } from '@/api/me';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { formatDate, formatDayMonth, today } from '@/i18n/format';
import { Button } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import {
  ChoiceField,
  FormBody,
  orNull,
  SelectField,
  TextField,
  toOptions,
  useForm,
} from '@/ui/form';
import { ask, toast, useAction } from '@/ui/overlays';
import { Chip, Empty, Facts, Load, Pager, Segments, Sheet, useFilters } from '@/ui/page';
import { Table } from '@/ui/table';

type Leave = Schema['LeaveRead'];
type Kind = Schema['LeaveKind'];

const KINDS: Kind[] = ['vacation', 'sick', 'unpaid', 'other'];
const TONE = { asked: 'warn', approved: 'good', declined: 'off' } as const;

export function daysOf({ starts_on, ends_on }: Leave): string {
  if (starts_on === ends_on) return formatDate(starts_on);
  return `${formatDayMonth(starts_on)} – ${formatDate(ends_on)}`;
}

const LeaveState = ({ leave }: { leave: Leave }) => (
  <Chip tone={TONE[leave.status]}>{t(`leaveStatus.${leave.status}`)}</Chip>
);

// --- everybody's ----------------------------------------------------------

export function LeavesTab() {
  const filters = useFilters();
  const canManage = useCan()('staff.manage');
  const [isAdding, setAdding] = useState(false);
  const [opened, setOpened] = useState<string | null>(null);
  const isNow = filters.get('show') !== 'all';
  const params = { query: { day_from: isNow ? today() : undefined, ...filters.paging } };
  const query = $api.useQuery(
    'get',
    '/staff-leaves',
    { params },
    { placeholderData: keepPreviousData },
  );
  const shown = query.data?.items.find(({ id }) => id === opened);
  return (
    <>
      <div className="filters">
        <Segments
          label={t('leave.all')}
          value={isNow ? 'now' : 'all'}
          options={[
            { value: 'now', label: t('leave.now') },
            { value: 'all', label: t('common.all') },
          ]}
          onChange={(show) => filters.set({ show: show === 'all' ? show : null })}
        />
        {canManage && (
          <Button icon={Plus} onClick={() => setAdding(true)}>
            {t('leave.write')}
          </Button>
        )}
      </div>
      <Sheet isFlush>
        <Load query={query}>
          {({ items, total }) =>
            items.length ? (
              <>
                <Table
                  rows={items}
                  rowKey={(row) => row.id}
                  onOpen={({ id }) => setOpened(id)}
                  columns={[
                    { title: t('staff.name'), cell: (row) => row.member.name },
                    { title: t('leave.days'), cell: daysOf },
                    {
                      title: t('leave.kind'),
                      cell: (row) => t(`leaveKind.${row.kind}`),
                      isWideOnly: true,
                    },
                    { title: t('common.status'), cell: (row) => <LeaveState leave={row} /> },
                    {
                      title: t('leave.lessons'),
                      cell: (row) =>
                        row.lessons > 0 && t('leave.lessonsLeft', { count: row.lessons }),
                    },
                  ]}
                />
                <Pager total={total} filters={filters} />
              </>
            ) : (
              <Empty text={t(isNow ? 'leave.nobody' : 'leave.empty')} />
            )
          }
        </Load>
      </Sheet>
      {isAdding && <LeaveForm onClose={() => setAdding(false)} />}
      {shown && <LeaveDialog leave={shown} onClose={() => setOpened(null)} />}
    </>
  );
}

/** Days off of one person, on their card. */
export function StaffLeaves({ staffId }: { staffId: string }) {
  const canManage = useCan()('staff.manage');
  const [isAdding, setAdding] = useState(false);
  const [opened, setOpened] = useState<string | null>(null);
  const params = { query: { staff_id: staffId, limit: 10 } };
  const query = $api.useQuery('get', '/staff-leaves', { params });
  const shown = query.data?.items.find(({ id }) => id === opened);
  return (
    <Sheet
      title={t('leave.all')}
      actions={
        canManage && (
          <Button size="small" icon={Plus} onClick={() => setAdding(true)}>
            {t('action.add')}
          </Button>
        )
      }
    >
      <Load query={query}>
        {({ items }) => <LeaveList items={items} onOpen={({ id }) => setOpened(id)} />}
      </Load>
      {isAdding && <LeaveForm staffId={staffId} onClose={() => setAdding(false)} />}
      {shown && <LeaveDialog leave={shown} onClose={() => setOpened(null)} />}
    </Sheet>
  );
}

export function LeaveList({
  items,
  onOpen,
}: {
  items: Leave[];
  onOpen: (leave: Leave) => void;
}) {
  if (!items.length) return <p className="muted">{t('leave.empty')}</p>;
  return (
    <ul className="plain-list">
      {items.map((leave) => (
        <li key={leave.id}>
          <button type="button" className="link" onClick={() => onOpen(leave)}>
            {daysOf(leave)}
          </button>
          <small>
            {t(`leaveKind.${leave.kind}`)} <LeaveState leave={leave} />
          </small>
        </li>
      ))}
    </ul>
  );
}

// --- one of them ----------------------------------------------------------

/** With `isMine` it is a question, otherwise the office writes what is agreed. */
export function LeaveForm({
  staffId,
  isMine,
  onClose,
}: {
  staffId?: string;
  isMine?: boolean;
  onClose: () => void;
}) {
  const colleagues = useColleagues();
  const form = useForm(
    {
      staff_id: staffId ?? '',
      kind: 'vacation' as Kind,
      starts_on: '',
      ends_on: '',
      reason: '',
    },
    async ({ staff_id, reason, ends_on, ...values }) => {
      const days = { ...values, ends_on: ends_on || values.starts_on, reason: orNull(reason) };
      await send(
        isMine
          ? api.POST('/my-work/leaves', { body: days })
          : api.POST('/staff-leaves', { body: { ...days, staff_id } }),
      );
      toast(t(isMine ? 'leave.asked' : 'leave.written'));
      onClose();
    },
  );
  return (
    <Dialog title={t(isMine ? 'leave.ask' : 'leave.write')} onClose={onClose}>
      <FormBody
        form={form}
        action={t(isMine ? 'leave.send' : 'action.save')}
        onCancel={onClose}
      >
        {!isMine && !staffId && (
          <SelectField
            form={form}
            name="staff_id"
            label={t('staff.name')}
            options={toOptions(colleagues)}
          />
        )}
        <ChoiceField
          form={form}
          name="kind"
          label={t('leave.kind')}
          options={KINDS.map((value) => ({ value, label: t(`leaveKind.${value}`) }))}
        />
        <div className="form-row">
          <TextField
            form={form}
            name="starts_on"
            label={t('leave.first')}
            type="date"
            min={isMine ? today() : undefined}
          />
          <TextField
            form={form}
            name="ends_on"
            label={t('leave.last')}
            hint={t('leave.lastHint')}
            type="date"
            min={form.values.starts_on || undefined}
            isOptional
          />
        </div>
        <TextField
          form={form}
          name="reason"
          label={t('leave.reason')}
          maxLength={300}
          isOptional
        />
      </FormBody>
    </Dialog>
  );
}

export function LeaveDialog({
  leave,
  isMine,
  onClose,
}: {
  leave: Leave;
  isMine?: boolean;
  onClose: () => void;
}) {
  const can = useCan();
  const { membership_id } = useMe();
  const { run, isBusy } = useAction();
  const params = { path: { leave_id: leave.id } };
  const isOwn = leave.member.id === membership_id && !can('settings.manage');
  const canAnswer = !isMine && can('staff.manage') && !isOwn;
  const form = useForm({ answer: leave.answer ?? '' }, async () => answer(true));

  async function answer(is_approved: boolean) {
    await send(
      api.POST('/staff-leaves/{leave_id}/answer', {
        params,
        body: { is_approved, answer: orNull(form.values.answer) },
      }),
    );
    toast(t(is_approved ? 'leave.approved' : 'leave.declined'));
    if (!is_approved || !leave.lessons) onClose();
  }

  async function remove() {
    const isSure = await ask({
      title: t('leave.deleteSure', { days: daysOf(leave) }),
      action: t(isMine ? 'leave.takeBack' : 'action.delete'),
      isDangerous: true,
    });
    if (!isSure) return;
    const isDone = await run(
      () =>
        send(
          isMine
            ? api.DELETE('/my-work/leaves/{leave_id}', { params })
            : api.DELETE('/staff-leaves/{leave_id}', { params }),
        ),
      t('common.deleted'),
    );
    if (isDone) onClose();
  }

  const isAsked = leave.status === 'asked';
  return (
    <Dialog title={isMine ? daysOf(leave) : leave.member.name} onClose={onClose}>
      <div className="facts-in-two">
        <Facts
          rows={[
            [t('leave.days'), daysOf(leave)],
            [t('leave.kind'), t(`leaveKind.${leave.kind}`)],
            [t('common.status'), <LeaveState key="state" leave={leave} />],
            [t('leave.reason'), leave.reason],
            [t('leave.answer'), leave.answer],
            [
              t('leave.lessons'),
              leave.lessons > 0 && t('leave.lessonsLeft', { count: leave.lessons }),
            ],
          ]}
        />
      </div>
      {canAnswer && isAsked && (
        <FormBody
          form={form}
          action={t('leave.approve')}
          other={
            <Button isBusy={isBusy} onClick={() => run(() => answer(false))}>
              {t('leave.decline')}
            </Button>
          }
        >
          <TextField
            form={form}
            name="answer"
            label={t('leave.answer')}
            hint={t('leave.answerHint')}
            maxLength={300}
            isOptional
          />
        </FormBody>
      )}
      {!isMine && leave.lessons > 0 && leave.status === 'approved' && can('groups.manage') && (
        <Substitute leave={leave} />
      )}
      <div className="form-actions">
        {(isMine ? isAsked : canAnswer) && (
          <Button variant="quiet" onClick={remove}>
            {t(isMine ? 'leave.takeBack' : 'action.delete')}
          </Button>
        )}
        {canAnswer && !isAsked && (
          // Plans change: the answer can be changed too.
          <Button
            isBusy={isBusy}
            onClick={() => run(() => answer(leave.status === 'declined'))}
          >
            {t(leave.status === 'declined' ? 'leave.approve' : 'leave.decline')}
          </Button>
        )}
      </div>
    </Dialog>
  );
}

function Substitute({ leave }: { leave: Leave }) {
  const teachers = useColleagues().filter(
    ({ id, is_teacher }) => is_teacher && id !== leave.member.id,
  );
  const form = useForm({ staff_id: '' }, async (body) => {
    const params = { path: { leave_id: leave.id } };
    const { taken, left } = await send(
      api.POST('/staff-leaves/{leave_id}/substitute', { params, body }),
    );
    toast(
      left ? t('leave.someTaken', { taken, left }) : t('leave.allTaken', { count: taken }),
      !taken,
    );
    form.set({ staff_id: '' });
  });
  return (
    <FormBody form={form} action={t('leave.substitute')}>
      <SelectField
        form={form}
        name="staff_id"
        label={t('leave.who')}
        hint={t('leave.whoHint')}
        options={toOptions(teachers)}
      />
    </FormBody>
  );
}
