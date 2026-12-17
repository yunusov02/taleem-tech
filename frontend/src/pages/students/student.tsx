import { Pencil, Plus, Trash2, Wallet } from 'lucide-react';
import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router';
import { $api, api, type Schema } from '@/api/client';
import { useCan, useMe } from '@/api/me';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { formatDate, formatMoment, formatMonth } from '@/i18n/format';
import { Button, IconButton } from '@/ui/button';
import { useCustomFacts } from '@/ui/custom-fields';
import { Dialog } from '@/ui/dialog';
import { ChoiceField, FormBody, MoneyField, TextField, useForm } from '@/ui/form';
import { Menu } from '@/ui/menu';
import { Balance } from '@/ui/money';
import { ask, toast, useAction } from '@/ui/overlays';
import { Chip, Empty, Facts, Load, Page, Pager, Segments, Sheet, useFilters } from '@/ui/page';
import { openPaper, paperUrl } from '@/ui/paper';
import { Table } from '@/ui/table';
import { CallHistory, PhoneLink } from '@/pages/calls/parts';
import { StudentCoins } from '@/pages/coins/coins';
import { EnrollDialog, EnrollmentList } from '@/pages/enrollments/enrollments';
import { StudentHome } from '@/pages/homes/home';
import { Instalments } from '@/pages/instalments/instalments';
import { MessageList } from '@/pages/messages/messages';
import { PaymentDialog } from '@/pages/payments/payment-dialog';
import { StudentCertificates } from '@/pages/study/certificates';
import { StudentProgress } from '@/pages/study/progress';
import { GuardianDialog, StudentDialog } from './student-form';
import { StudentStatusChip } from './students';

type Student = Schema['StudentDetail'];

export function StudentPage() {
  const { id = '' } = useParams();
  const query = $api.useQuery('get', '/students/{student_id}', {
    params: { path: { student_id: id } },
  });
  return <Load query={query}>{(student) => <Profile student={student} />}</Load>;
}

function Profile({ student }: { student: Student }) {
  const can = useCan();
  const navigate = useNavigate();
  const { run } = useAction();
  const custom = useCustomFacts('student', student.custom_values);
  const [opened, setOpened] = useState<'edit' | 'pay' | 'refund' | 'correct' | 'enroll' | null>(null);
  const close = () => setOpened(null);
  const name = `${student.first_name} ${student.last_name}`;

  async function remove() {
    const isSure = await ask({
      title: t('common.deleteSure', { name }),
      text: t('student.deleteText'),
      action: t('action.delete'),
      isDangerous: true,
    });
    if (!isSure) return;
    const params = { path: { student_id: student.id } };
    const isDone = await run(
      () => send(api.DELETE('/students/{student_id}', { params }), { isLeaving: true }),
      t('common.deleted'),
    );
    if (isDone) navigate('/students');
  }

  return (
    <Page
      title={name}
      back={{ to: '/students', label: t('menu.students') }}
      note={
        <>
          {student.phone_number && (
            <PhoneLink number={student.phone_number} />
          )}
          <StudentStatusChip status={student.status} />
        </>
      }
      actions={
        <>
          {can('payments.create') && (
            <Button variant="primary" icon={Wallet} onClick={() => setOpened('pay')}>
              {t('payment.take')}
            </Button>
          )}
          <Menu
            label={t('action.manage')}
            actions={[
              ...(can('students.manage')
                ? [
                    { label: t('action.edit'), icon: Pencil, onSelect: () => setOpened('edit') },
                    {
                      label: t('card.ofStudent'),
                      onSelect: () => openPaper(`/students/${student.id}/card`),
                    },
                  ]
                : []),
              ...(can('payments.cancel')
                ? [{ label: t('payment.refund'), onSelect: () => setOpened('refund') }]
                : []),
              ...(can('prices.manage')
                ? [{ label: t('student.correction'), onSelect: () => setOpened('correct') }]
                : []),
              ...(can('students.manage')
                ? [{ label: t('action.delete'), icon: Trash2, isDangerous: true, onSelect: remove }]
                : []),
            ]}
          />
        </>
      }
    >
      <div className="columns">
        <div>
          {can('groups.read') && (
            <Places student={student} onAdd={() => setOpened('enroll')} />
          )}
          <History student={student} />
          <CallHistory student_id={student.id} />
        </div>
        <div>
          {student.balance !== null && student.balance !== undefined && (
            <Sheet>
              <p className="muted">{t('student.balance')}</p>
              <p className="big-number">
                <Balance value={student.balance} />
              </p>
              <Instalments studentId={student.id} balance={student.balance} />
            </Sheet>
          )}
          <Guardians student={student} />
          {can('students.manage') && <Contracts studentId={student.id} />}
          <StudentCertificates studentId={student.id} />
          <StudentHome student={student} />
          <Sheet title={t('student.info')}>
            <Facts
              rows={[
                [t('student.code'), student.code],
                [t('common.branch'), student.branch.name],
                [t('student.birthday'), student.birthday && formatDate(student.birthday)],
                [t('student.gender'), student.gender && t(`gender.${student.gender}`)],
                [t('student.address'), student.address],
                [t('student.notes'), student.notes],
                [t('student.since'), formatDate(student.created_at)],
                [
                  t('student.referredBy'),
                  student.referred_by && (
                    <Link to={`/students/${student.referred_by.id}`}>
                      {student.referred_by.name}
                    </Link>
                  ),
                ],
                [
                  t('student.hasBrought'),
                  student.has_brought?.length
                    ? student.has_brought.map(({ id, name: friend }) => (
                        <Link key={id} to={`/students/${id}`} className="line">
                          {friend}
                        </Link>
                      ))
                    : null,
                ],
                ...custom,
              ]}
            />
          </Sheet>
        </div>
      </div>
      {opened === 'edit' && <StudentDialog student={student} onClose={close} />}
      {opened === 'enroll' && <EnrollDialog student={student} onClose={close} />}
      {opened === 'correct' && <CorrectionDialog student={student} onClose={close} />}
      {(opened === 'pay' || opened === 'refund') && (
        <PaymentDialog
          student={{ id: student.id, name }}
          isRefund={opened === 'refund'}
          onClose={close}
        />
      )}
    </Page>
  );
}

function Places({ student, onAdd }: { student: Student; onAdd: () => void }) {
  const canManage = useCan()('groups.manage');
  const query = $api.useQuery('get', '/enrollments', {
    params: { query: { student_id: student.id, limit: 100 } },
  });
  return (
    <Sheet
      isFlush
      title={t('student.groups')}
      actions={
        canManage && (
          <Button size="small" icon={Plus} onClick={onAdd}>
            {t('enroll.add')}
          </Button>
        )
      }
    >
      <Load query={query}>
        {({ items }) =>
          items.length ? (
            <EnrollmentList items={items} shows="group" />
          ) : (
            <Empty text={t('student.noGroups')} />
          )
        }
      </Load>
    </Sheet>
  );
}

function Guardians({ student }: { student: Student }) {
  const canManage = useCan()('students.manage');
  const { run } = useAction();
  const [opened, setOpened] = useState<Schema['GuardianRead'] | 'new' | null>(null);
  const guardians = student.guardians ?? [];

  async function remove(guardian: Schema['GuardianRead']) {
    const isSure = await ask({
      title: t('common.deleteSure', { name: guardian.full_name }),
      action: t('action.delete'),
      isDangerous: true,
    });
    if (!isSure) return;
    const path = { student_id: student.id, guardian_id: guardian.id };
    await run(
      () =>
        send(
          api.DELETE('/students/{student_id}/guardians/{guardian_id}', { params: { path } }),
        ),
      t('common.deleted'),
    );
  }

  return (
    <Sheet
      title={t('student.guardians')}
      actions={
        canManage && (
          <Button size="small" icon={Plus} onClick={() => setOpened('new')}>
            {t('action.add')}
          </Button>
        )
      }
    >
      {guardians.length ? (
        <ul className="people">
          {guardians.map((guardian) => (
            <li key={guardian.id}>
              <div>
                <strong>{guardian.full_name}</strong>
                <small>
                  {t(`relation.${guardian.relation}`)}
                  {guardian.is_primary && `, ${t('guardian.primary').toLowerCase()}`}
                </small>
                <PhoneLink number={guardian.phone_number} hasIcon />
              </div>
              {canManage && (
                <Menu
                  label={t('action.manage')}
                  actions={[
                    { label: t('action.edit'), icon: Pencil, onSelect: () => setOpened(guardian) },
                    {
                      label: t('action.delete'),
                      icon: Trash2,
                      isDangerous: true,
                      onSelect: () => remove(guardian),
                    },
                  ]}
                />
              )}
            </li>
          ))}
        </ul>
      ) : (
        <p className="muted">{t('student.noGuardians')}</p>
      )}
      {opened && (
        <GuardianDialog
          studentId={student.id}
          guardian={opened === 'new' ? undefined : opened}
          onClose={() => setOpened(null)}
        />
      )}
    </Sheet>
  );
}

/** They are made from the menu of a place in a group, so an empty list says nothing. */
function Contracts({ studentId }: { studentId: string }) {
  const { run } = useAction();
  const { data } = $api.useQuery('get', '/contracts', {
    params: { query: { student_id: studentId } },
  });
  if (!data?.length) return null;

  async function remove({ id, number }: Schema['ContractRead']) {
    const isSure = await ask({
      title: t('common.deleteSure', { name: t('contract.number', { number }) }),
      text: t('contract.deleteText'),
      action: t('action.delete'),
      isDangerous: true,
    });
    if (!isSure) return;
    const params = { path: { contract_id: id } };
    await run(() => send(api.DELETE('/contracts/{contract_id}', { params })), t('common.deleted'));
  }

  return (
    <Sheet title={t('contract.list')}>
      <ul className="people">
        {data.map((contract) => (
          <li key={contract.id}>
            <div>
              <a href={paperUrl(`/contracts/${contract.id}/file`)} target="_blank" rel="noreferrer">
                {t('contract.number', { number: contract.number })}
              </a>
              <small>{formatDate(contract.signed_on)}</small>
            </div>
            <IconButton
              icon={Trash2}
              label={`${t('action.delete')}: ${t('contract.number', { number: contract.number })}`}
              onClick={() => remove(contract)}
            />
          </li>
        ))}
      </ul>
    </Sheet>
  );
}

// --- money and attendance -------------------------------------------------

const HISTORY = [
  { value: 'account', text: 'student.account', needs: 'payments.read', View: Account },
  { value: 'attendance', text: 'student.attendance', needs: 'students.read', View: Attendance },
  { value: 'progress', text: 'progress.title', needs: 'students.read', View: StudentProgress },
  { value: 'coins', text: 'coins.title', needs: 'students.read', View: Coins },
  { value: 'messages', text: 'menu.messages', needs: 'students.manage', View: Messages },
] as const;

function History({ student }: { student: Student }) {
  const filters = useFilters();
  const can = useCan();
  const { uses_coins } = useMe().centre;
  const tabs = HISTORY.filter(({ value, needs }) => can(needs) && (value !== 'coins' || uses_coins));
  const shown = tabs.find(({ value }) => value === filters.get('tab')) ?? tabs[0];
  if (!shown) return null;
  return (
    <Sheet
      isFlush
      title={
        tabs.length > 1 ? (
          <Segments
            label={t('student.account')}
            value={shown.value}
            options={tabs.map(({ value, text }) => ({ value, label: t(text) }))}
            onChange={(tab) => filters.set({ tab })}
          />
        ) : (
          t(shown.text)
        )
      }
    >
      <shown.View id={student.id} student={student} />
    </Sheet>
  );
}

function Coins({ student: { id, first_name, last_name } }: { student: Student }) {
  return <StudentCoins id={id} name={`${first_name} ${last_name}`} />;
}

function Messages({ id }: { id: string }) {
  return <MessageList studentId={id} />;
}

/** Why there is a bonus; other rows carry what a person has written. */
function noteOf({ referral, description }: Schema['LedgerRead'], id: string): string | null {
  if (!referral || description) return description;
  return referral.id === id
    ? t('ledger.cameByFriend')
    : t('ledger.broughtFriend', { name: referral.name });
}

function Account({ id }: { id: string }) {
  const filters = useFilters();
  const query = $api.useQuery('get', '/students/{student_id}/ledger', {
    params: { path: { student_id: id }, query: filters.paging },
  });
  return (
    <Load query={query}>
      {({ items, total }) =>
        items.length ? (
          <>
            <Table
              rows={items}
              rowKey={(row) => row.id}
              columns={[
                {
                  title: t('student.account'),
                  cell: (row) => (
                    <>
                      {t(`ledger.${row.kind}`)}
                      {row.period && `, ${formatMonth(row.period).toLowerCase()}`}
                    </>
                  ),
                },
                { title: t('common.date'), cell: (row) => formatDate(row.occurred_on) },
                { title: t('common.note'), cell: (row) => noteOf(row, id), isWideOnly: true },
                {
                  title: t('common.amount'),
                  cell: (row) => <Balance value={row.amount} />,
                  isNumber: true,
                },
              ]}
            />
            <Pager total={total} filters={filters} />
          </>
        ) : (
          <Empty text={t('student.noEntries')} />
        )
      }
    </Load>
  );
}

const TONE = { present: 'good', late: 'warn', absent: 'bad', excused: 'info' } as const;

function Attendance({ id }: { id: string }) {
  const filters = useFilters();
  const query = $api.useQuery('get', '/students/{student_id}/attendance', {
    params: { path: { student_id: id }, query: filters.paging },
  });
  return (
    <Load query={query}>
      {({ items, total }) =>
        items.length ? (
          <>
            <Table
              rows={items}
              rowKey={(row) => row.lesson_id}
              to={(row) => `/lessons/${row.lesson_id}`}
              columns={[
                { title: t('common.time'), cell: (row) => formatMoment(row.starts_at) },
                { title: t('enroll.group'), cell: (row) => row.group.name },
                {
                  title: t('common.status'),
                  cell: (row) => (
                    <Chip tone={TONE[row.status]}>{t(`attendance.${row.status}`)}</Chip>
                  ),
                },
                { title: t('common.note'), cell: (row) => row.note, isWideOnly: true },
              ]}
            />
            <Pager total={total} filters={filters} />
          </>
        ) : (
          <Empty text={t('student.noAttendance')} />
        )
      }
    </Load>
  );
}

function CorrectionDialog({ student, onClose }: { student: Student; onClose: () => void }) {
  const form = useForm(
    { sign: 'plus' as 'plus' | 'minus', amount: '', description: '' },
    async ({ sign, amount, description }) => {
      await send(
        api.POST('/students/{student_id}/ledger', {
          params: { path: { student_id: student.id } },
          body: {
            kind: 'adjustment',
            amount: sign === 'minus' ? `-${amount}` : amount,
            description,
          },
        }),
      );
      toast(t('student.correctionDone'));
      onClose();
    },
  );
  return (
    <Dialog title={t('student.correction')} onClose={onClose}>
      <FormBody form={form} action={t('student.correction')} onCancel={onClose}>
        <ChoiceField
          form={form}
          name="sign"
          label={t('student.correctionSign')}
          options={[
            { value: 'plus', label: t('student.correctionPlus') },
            { value: 'minus', label: t('student.correctionMinus') },
          ]}
        />
        <MoneyField form={form} name="amount" label={t('payment.amount')} />
        <TextField
          form={form}
          name="description"
          label={t('student.reason')}
          minLength={3}
          maxLength={500}
        />
      </FormBody>
    </Dialog>
  );
}
