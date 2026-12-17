import { KeyRound, Pencil, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router';
import { $api, api, type Schema } from '@/api/client';
import { useBranches } from '@/api/lists';
import { useCan, useMe } from '@/api/me';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { formatDate, formatPhone, formatTime, WEEKDAYS } from '@/i18n/format';
import { Button } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import { FormBody, useForm } from '@/ui/form';
import { Menu, type MenuAction } from '@/ui/menu';
import { ask, toast, useAction } from '@/ui/overlays';
import { Chip, Facts, Load, Page, Sheet } from '@/ui/page';
import { SalaryRules } from '@/pages/pay/rules';
import { StaffDocuments } from '@/pages/work/documents';
import { StaffKpi } from '@/pages/work/kpi';
import { StaffLeaves } from '@/pages/work/leaves';
import { StaffObservations } from '@/pages/work/observations';
import { StaffAttendance } from './attendance';
import { ResetPasswordDialog, StaffDialog } from './staff-form';

type Staff = Schema['StaffRead'];
type Hours = Schema['WorkHoursRead'];

export function StaffPage() {
  const { id = '' } = useParams();
  const query = $api.useQuery('get', '/staff/{staff_id}', {
    params: { path: { staff_id: id } },
  });
  return <Load query={query}>{(staff) => <StaffCard staff={staff} />}</Load>;
}

function StaffCard({ staff }: { staff: Staff }) {
  const can = useCan();
  const { membership_id } = useMe();
  const navigate = useNavigate();
  const { run } = useAction();
  const branches = useBranches();
  const [opened, setOpened] = useState<'edit' | 'password' | null>(null);
  const close = () => setOpened(null);
  const name = `${staff.first_name} ${staff.last_name}`;
  const params = { path: { staff_id: staff.id } };

  function setActive(is_active: boolean) {
    run(
      () => send(api.PATCH('/staff/{staff_id}', { params, body: { is_active } })),
      t(is_active ? 'staff.activated' : 'staff.deactivated'),
    );
  }

  async function remove() {
    const isSure = await ask({
      title: t('common.deleteSure', { name }),
      text: t('staff.deleteText'),
      action: t('action.delete'),
      isDangerous: true,
    });
    if (!isSure) return;
    const isDone = await run(
      () => send(api.DELETE('/staff/{staff_id}', { params }), { isLeaving: true }),
      t('common.deleted'),
    );
    if (isDone) navigate('/staff');
  }

  const actions: MenuAction[] = [
    { label: t('action.edit'), icon: Pencil, onSelect: () => setOpened('edit') },
  ];
  if (staff.id !== membership_id)
    actions.push(
      { label: t('staff.reset'), icon: KeyRound, onSelect: () => setOpened('password') },
      staff.is_active
        ? { label: t('staff.deactivate'), isDangerous: true, onSelect: () => setActive(false) }
        : { label: t('staff.activate'), onSelect: () => setActive(true) },
      { label: t('action.delete'), icon: Trash2, isDangerous: true, onSelect: remove },
    );

  return (
    <Page
      title={name}
      back={{ to: '/staff', label: t('menu.staff') }}
      note={
        <>
          <a href={`tel:${staff.phone_number}`} className="number">
            {formatPhone(staff.phone_number)}
          </a>
          {staff.roles.map((role) => (
            <Chip key={role.id}>{role.name}</Chip>
          ))}
          {!staff.is_active && <Chip tone="off">{t('staff.off')}</Chip>}
        </>
      }
      actions={can('accounts.manage') && <Menu label={t('action.manage')} actions={actions} />}
    >
      <div className="columns">
        <div>
          {can('groups.read') && <Groups staffId={staff.id} />}
          <StaffKpi staffId={staff.id} />
          <StaffObservations staffId={staff.id} />
          {can('payroll.read') && <SalaryRules staffId={staff.id} />}
          <StaffAttendance staffId={staff.id} canManage={can('staff.manage')} />
          <WorkHours staffId={staff.id} canManage={can('staff.manage')} />
        </div>
        <div>
          <Sheet title={t('staff.info')}>
            <Facts
              rows={[
                [t('staff.username'), staff.username],
                [t('staff.email'), staff.email],
                [
                  t('staff.branches'),
                  staff.branch_ids === null
                    ? t('common.allBranches')
                    : branches
                        .filter(({ id }) => staff.branch_ids?.includes(id))
                        .map((branch) => branch.name)
                        .join(', '),
                ],
                [t('staff.hiredOn'), formatDate(staff.hired_on)],
                [t('staff.leftOn'), staff.left_on && formatDate(staff.left_on)],
              ]}
            />
          </Sheet>
          <StaffLeaves staffId={staff.id} />
          {can('staff.manage') && <StaffDocuments staffId={staff.id} />}
        </div>
      </div>
      {opened === 'edit' && <StaffDialog staff={staff} onClose={close} />}
      {opened === 'password' && <ResetPasswordDialog staff={staff} onClose={close} />}
    </Page>
  );
}

function Groups({ staffId }: { staffId: string }) {
  const query = $api.useQuery('get', '/groups', {
    params: { query: { teacher_id: staffId, status: 'active', limit: 100 } },
  });
  return (
    <Load query={query}>
      {({ items }) =>
        items.length > 0 && (
          <Sheet title={t('staff.groups')}>
            <ul className="plain-list">
              {items.map(({ id, name, branch }) => (
                <li key={id}>
                  <Link to={`/groups/${id}`}>{name}</Link>
                  <small>{branch.name}</small>
                </li>
              ))}
            </ul>
          </Sheet>
        )
      }
    </Load>
  );
}

// --- working hours --------------------------------------------------------

function WorkHours({ staffId, canManage }: { staffId: string; canManage: boolean }) {
  const [isEditing, setEditing] = useState(false);
  const query = $api.useQuery('get', '/staff/{staff_id}/work-hours', {
    params: { path: { staff_id: staffId } },
  });
  return (
    <Sheet
      title={t('staff.hours')}
      actions={
        canManage && (
          <Button size="small" icon={Pencil} onClick={() => setEditing(true)}>
            {t('action.edit')}
          </Button>
        )
      }
    >
      <Load query={query}>
        {(days) => (
          <>
            {days.length ? (
              <ul className="hours">
                {WEEKDAYS.flatMap((weekday) =>
                  days
                    .filter((day) => day.weekday === weekday)
                    .map((day) => (
                      <li key={weekday}>
                        <span>{t(`weekday.${weekday}`)}</span>
                        <span className="number">
                          {formatTime(day.start_time)}–{formatTime(day.end_time)}
                        </span>
                      </li>
                    )),
                )}
              </ul>
            ) : (
              <p className="muted">{t('staff.noHours')}</p>
            )}
            {isEditing && (
              <HoursDialog staffId={staffId} days={days} onClose={() => setEditing(false)} />
            )}
          </>
        )}
      </Load>
    </Sheet>
  );
}

function HoursDialog({
  staffId,
  days,
  onClose,
}: {
  staffId: string;
  days: Hours[];
  onClose: () => void;
}) {
  const form = useForm(
    {
      days: WEEKDAYS.map((weekday) => {
        const day = days.find((one) => one.weekday === weekday);
        return {
          weekday,
          works: !!day,
          start_time: formatTime(day?.start_time ?? '09:00'),
          end_time: formatTime(day?.end_time ?? '18:00'),
        };
      }),
    },
    async (values) => {
      await send(
        api.PUT('/staff/{staff_id}/work-hours', {
          params: { path: { staff_id: staffId } },
          body: {
            days: values.days
              .filter(({ works }) => works)
              .map(({ weekday, start_time, end_time }) => ({ weekday, start_time, end_time })),
          },
        }),
      );
      toast(t('common.saved'));
      onClose();
    },
  );
  type Day = (typeof form.values.days)[number];
  function change(weekday: Day['weekday'], changes: Partial<Day>) {
    form.set({
      days: form.values.days.map((day) =>
        day.weekday === weekday ? { ...day, ...changes } : day,
      ),
    });
  }
  return (
    <Dialog title={t('staff.hours')} onClose={onClose}>
      <FormBody form={form} action={t('action.save')} onCancel={onClose}>
        <ul className="hours hours--edit">
          {form.values.days.map((day) => {
            const name = t(`weekday.${day.weekday}`);
            return (
              <li key={day.weekday}>
                <label className="check">
                  <input
                    type="checkbox"
                    checked={day.works}
                    onChange={({ target }) => change(day.weekday, { works: target.checked })}
                  />
                  <span>{name}</span>
                </label>
                {day.works && (
                  <span className="field">
                    <input
                      type="time"
                      required
                      aria-label={`${name}: ${t('group.start')}`}
                      value={day.start_time}
                      onChange={({ target }) =>
                        change(day.weekday, { start_time: target.value })
                      }
                    />
                    <input
                      type="time"
                      required
                      aria-label={`${name}: ${t('group.end')}`}
                      value={day.end_time}
                      onChange={({ target }) => change(day.weekday, { end_time: target.value })}
                    />
                  </span>
                )}
              </li>
            );
          })}
        </ul>
      </FormBody>
    </Dialog>
  );
}
