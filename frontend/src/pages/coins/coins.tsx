import { Coins as CoinIcon, Gift } from 'lucide-react';
import { useState } from 'react';
import { $api, api, type Schema } from '@/api/client';
import { useCan } from '@/api/me';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { formatDate, formatNumber } from '@/i18n/format';
import { Button } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import { Checks, ChoiceField, FormBody, TextField, useForm } from '@/ui/form';
import { toast } from '@/ui/overlays';
import { Empty, Load } from '@/ui/page';
import { Table } from '@/ui/table';
import { OrderDialog, OrderRows } from './orders';

type Person = { id: string; name: string };

export function signed(value: number): string {
  return `${value < 0 ? '−' : '+'}${formatNumber(Math.abs(value))}`;
}

export function reasonOf({ kind, amount, reason }: Schema['CoinEntryRead']): string {
  if (kind === 'gift') return reason ?? t('coins.gift');
  if (kind === 'lesson') return t(amount > 0 ? 'coins.forLesson' : 'coins.lessonUndone');
  return t(amount < 0 ? 'coins.forPrize' : 'coins.prizeUndone');
}

export function StudentCoins({ id, name }: Person) {
  const can = useCan();
  const [opened, setOpened] = useState<'give' | 'order' | null>(null);
  const query = $api.useQuery('get', '/students/{student_id}/coins', {
    params: { path: { student_id: id } },
  });
  const close = () => setOpened(null);
  return (
    <Load query={query}>
      {({ balance, entries, orders }) => {
        const waiting = orders.filter(({ status }) => status === 'new');
        return (
          <>
            <div className="coins__head">
              <p>
                <CoinIcon aria-hidden />
                <strong>{t('coins.count', { count: formatNumber(balance) })}</strong>
              </p>
              <div className="row-actions">
                {can(['attendance.mark', 'students.manage']) && (
                  <Button size="small" onClick={() => setOpened('give')}>
                    {t('coins.give')}
                  </Button>
                )}
                {can('students.manage') && (
                  <Button size="small" icon={Gift} onClick={() => setOpened('order')}>
                    {t('coins.order')}
                  </Button>
                )}
              </div>
            </div>
            {waiting.length > 0 && <OrderRows rows={waiting} />}
            {entries.length ? (
              <Table
                rows={entries}
                rowKey={(row) => row.id}
                columns={[
                  { title: t('coins.reason'), cell: reasonOf },
                  { title: t('common.date'), cell: (row) => formatDate(row.created_at) },
                  {
                    title: t('coins.givenBy'),
                    cell: (row) => row.created_by?.name,
                    isWideOnly: true,
                  },
                  {
                    title: t('coins.title'),
                    cell: (row) => signed(row.amount),
                    isNumber: true,
                  },
                ]}
              />
            ) : (
              <Empty text={t('coins.none')} />
            )}
            {opened === 'give' && <GiveDialog students={[{ id, name }]} onClose={close} />}
            {opened === 'order' && (
              <OrderDialog student={{ id, name }} balance={balance} onClose={close} />
            )}
          </>
        );
      }}
    </Load>
  );
}

/** The order of the month: whoever spends coins does not fall behind. */
export function GroupCoins({ groupId }: { groupId: string }) {
  const canGive = useCan()(['attendance.mark', 'students.manage']);
  const [isGiving, setGiving] = useState(false);
  const query = $api.useQuery('get', '/groups/{group_id}/coins', {
    params: { path: { group_id: groupId } },
  });
  return (
    <section className="sheet sheet--flush">
      <header className="sheet__head">
        <h2>{t('coins.rating')}</h2>
        {canGive && (
          <div className="sheet__actions">
            <Button
              size="small"
              icon={CoinIcon}
              disabled={!query.data?.length}
              onClick={() => setGiving(true)}
            >
              {t('coins.give')}
            </Button>
          </div>
        )}
      </header>
      <Load query={query}>
        {(rows) =>
          rows.length ? (
            <Table
              rows={rows}
              rowKey={(row) => row.student.id}
              to={(row) => `/students/${row.student.id}?tab=coins`}
              columns={[
                { title: t('payment.student'), cell: (row) => row.student.name },
                {
                  title: t('coins.thisMonth'),
                  cell: (row) => formatNumber(row.earned),
                  isNumber: true,
                },
                {
                  title: t('coins.balance'),
                  cell: (row) => formatNumber(row.balance),
                  isNumber: true,
                },
              ]}
            />
          ) : (
            <Empty text={t('group.noStudents')} />
          )
        }
      </Load>
      {isGiving && query.data && (
        <GiveDialog
          students={query.data.map(({ student }) => student)}
          onClose={() => setGiving(false)}
        />
      )}
    </section>
  );
}

const USUAL = ['5', '10', '20', '50'];

function GiveDialog({ students, onClose }: { students: Person[]; onClose: () => void }) {
  const canTake = useCan()('students.manage');
  const isOne = students.length === 1;
  const [chosen, setChosen] = useState(isOne ? students.map(({ id }) => id) : []);
  const form = useForm(
    { sign: 'plus' as 'plus' | 'minus', amount: '10', reason: '' },
    async ({ sign, amount, reason }) => {
      await send(
        api.POST('/coins', {
          body: {
            student_ids: chosen,
            amount: Number(amount) * (sign === 'minus' ? -1 : 1),
            reason,
          },
        }),
      );
      toast(t(sign === 'minus' ? 'coins.taken' : 'coins.given'));
      onClose();
    },
  );
  const isTaking = form.values.sign === 'minus';
  return (
    <Dialog title={isOne ? students[0]!.name : t('coins.give')} onClose={onClose}>
      <FormBody
        form={form}
        action={t(isTaking ? 'coins.take' : 'coins.give')}
        onCancel={onClose}
      >
        {!isOne && (
          <Checks
            label={t('coins.toWhom')}
            options={students}
            chosen={chosen}
            error={form.wrong('student_ids') && t('coins.chooseSomebody')}
            onChange={setChosen}
          />
        )}
        {canTake && (
          <ChoiceField
            form={form}
            name="sign"
            label={t('coins.what')}
            options={[
              { value: 'plus', label: t('coins.give') },
              { value: 'minus', label: t('coins.take') },
            ]}
          />
        )}
        <TextField
          form={form}
          name="amount"
          label={t('coins.howMany')}
          inputMode="numeric"
          list="usual-coins"
          autoComplete="off"
        />
        <datalist id="usual-coins">
          {USUAL.map((value) => (
            <option key={value} value={value} />
          ))}
        </datalist>
        <TextField
          form={form}
          name="reason"
          label={t('coins.reason')}
          hint={t('coins.reasonHint')}
          maxLength={200}
        />
      </FormBody>
    </Dialog>
  );
}
