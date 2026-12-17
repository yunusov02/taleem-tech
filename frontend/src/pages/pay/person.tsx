import { Undo2 } from 'lucide-react';
import { useState } from 'react';
import { useParams } from 'react-router';
import { $api, api, type Schema } from '@/api/client';
import { useCan, useMe } from '@/api/me';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { formatDate, formatMoney, formatMonth } from '@/i18n/format';
import { Button, IconButton } from '@/ui/button';
import { Menu, type MenuAction } from '@/ui/menu';
import { useAction } from '@/ui/overlays';
import { Chip, Empty, Load, Page, Sheet } from '@/ui/page';
import { Breakdown, PaySheet, STATUS_TONE } from './breakdown';
import { AdvanceDialog, ExtrasDialog, PayDialog, ReasonDialog } from './dialogs';
import { MonthPicker, useMonth } from './month-picker';

type Details = Schema['PayDetails'];

/** The pay of one person, for those who count it. */
export function PersonPayPage() {
  const { id = '' } = useParams();
  const month = useMonth();
  const query = $api.useQuery('get', '/payrolls/details/{staff_id}', {
    params: { path: { staff_id: id }, query: { period: month } },
  });
  const staff = $api.useQuery('get', '/staff/{staff_id}', { params: { path: { staff_id: id } } });
  const canManage = useCan()('payroll.manage');
  const name = staff.data && `${staff.data.first_name} ${staff.data.last_name}`;
  return (
    <Load query={query}>
      {(details) => (
        <PersonPay
          key={month}
          name={name ?? ''}
          staffId={id}
          details={details}
          canManage={canManage}
        />
      )}
    </Load>
  );
}

type Opened = 'pay' | 'advance' | 'extras' | 'back' | { line: string };

function PersonPay({
  name,
  staffId,
  details,
  canManage,
}: {
  name: string;
  staffId: string;
  details: Details;
  canManage: boolean;
}) {
  const { payroll } = details;
  const month = details.period;
  const { run, isBusy } = useAction();
  const [opened, setOpened] = useState<Opened | null>(null);
  const close = () => setOpened(null);
  const status = payroll?.status;
  const params = { path: { payroll_id: payroll?.id ?? '' } };

  function count() {
    const body = { period: month, staff_ids: [staffId] };
    run(() => send(api.POST('/payrolls/count', { body })), t('pay.counted'));
  }
  function approve() {
    run(() => send(api.POST('/payrolls/{payroll_id}/approve', { params })), t('pay.approved'));
  }

  const actions: MenuAction[] = [];
  if (!status || status === 'draft')
    actions.push({ label: t('pay.giveAdvance'), onSelect: () => setOpened('advance') });
  if (status === 'draft')
    actions.push(
      { label: t('pay.extras'), onSelect: () => setOpened('extras') },
      { label: t('pay.countAgain'), onSelect: count },
    );
  if (status && status !== 'draft')
    actions.push({
      label: t(status === 'paid' ? 'pay.unpay' : 'pay.toDraft'),
      icon: Undo2,
      isDangerous: true,
      onSelect: () => setOpened('back'),
    });

  return (
    <Page
      title={name}
      back={{ to: `/pay?month=${month.slice(0, 7)}`, label: t('menu.pay') }}
      note={
        status && (
          <>
            <Chip tone={STATUS_TONE[status]}>{t(`payrollStatus.${status}`)}</Chip>
            {payroll.paid_at && <span>{formatDate(payroll.paid_at)}</span>}
          </>
        )
      }
      actions={
        canManage && (
          <>
            {!status && (
              <Button variant="primary" isBusy={isBusy} onClick={count}>
                {t('pay.count')}
              </Button>
            )}
            {status === 'draft' && (
              <Button variant="primary" isBusy={isBusy} onClick={approve}>
                {t('pay.approve')}
              </Button>
            )}
            {status === 'approved' && (
              <Button variant="primary" onClick={() => setOpened('pay')}>
                {t('pay.pay')}
              </Button>
            )}
            <Menu label={t('action.manage')} actions={actions} />
          </>
        )
      }
    >
      <PayDetailsView
        details={details}
        action={
          canManage && status === 'draft'
            ? (line) =>
                line.kind === 'advance' && (
                  <IconButton
                    icon={Undo2}
                    label={t('pay.cancelAdvance')}
                    onClick={() => setOpened({ line: line.id })}
                  />
                )
            : undefined
        }
      />
      {payroll && opened === 'pay' && (
        <PayDialog payroll={payroll} month={month} total={payroll.total} onClose={close} />
      )}
      {opened === 'advance' && (
        <AdvanceDialog staffId={staffId} month={month} onClose={close} />
      )}
      {payroll && opened === 'extras' && <ExtrasDialog payroll={payroll} onClose={close} />}
      {payroll && opened === 'back' && (
        <ReasonDialog
          title={t(status === 'paid' ? 'pay.unpay' : 'pay.toDraft')}
          text={t(status === 'paid' ? 'pay.unpayText' : 'pay.toDraftText')}
          action={t(status === 'paid' ? 'pay.unpay' : 'pay.toDraft')}
          onSend={(reason) =>
            send(api.POST('/payrolls/{payroll_id}/step-back', { params, body: { reason } }))
          }
          onClose={close}
        />
      )}
      {opened !== null && typeof opened === 'object' && (
        <ReasonDialog
          title={t('pay.cancelAdvance')}
          text={t('pay.cancelAdvanceText')}
          action={t('pay.cancelAdvance')}
          onSend={(reason) =>
            send(
              api.POST('/payrolls/{payroll_id}/advances/{line_id}/cancel', {
                params: { path: { ...params.path, line_id: opened.line } },
                body: { reason },
              }),
            )
          }
          onClose={close}
        />
      )}
    </Page>
  );
}

function PayDetailsView({
  details,
  action,
}: {
  details: Details;
  action?: Parameters<typeof PaySheet>[0]['action'];
}) {
  const { payroll, earnings, unmarked } = details;
  const now = earnings.reduce((total, earning) => total + Number(earning.amount), 0);
  return (
    <>
      <div className="filters">
        <MonthPicker />
      </div>
      {unmarked > 0 && (
        <p className="hint-box hint-box--warn">{t('pay.unmarked', { count: unmarked })}</p>
      )}
      <div className="pay-columns">
        <Sheet title={t('pay.sheet')}>
          {payroll?.lines.length ? (
            <PaySheet payroll={payroll} action={action} />
          ) : earnings.length ? (
            <>
              <p className="pay-now">
                {t('pay.soFar')}
                <strong>{formatMoney(now)}</strong>
              </p>
              <p className="muted">{t('pay.soFarText')}</p>
            </>
          ) : (
            <Empty text={t('pay.nothing')} />
          )}
        </Sheet>
        {earnings.some(({ lessons }) => lessons.length) && <Breakdown earnings={earnings} />}
      </div>
    </>
  );
}

/** Everybody sees their own pay, and nobody else's. */
export function MyPayPage() {
  const month = useMonth();
  const { user } = useMe();
  const query = $api.useQuery('get', '/my-pay', { params: { query: { period: month } } });
  return (
    <Page title={t('menu.myPay')} note={`${user.first_name} ${user.last_name}, ${formatMonth(month)}`}>
      <Load query={query}>{(details) => <PayDetailsView details={details} />}</Load>
    </Page>
  );
}
