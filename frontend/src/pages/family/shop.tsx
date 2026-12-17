import { ArrowLeft, Coins } from 'lucide-react';
import { Link, Navigate } from 'react-router';
import { $api, api, type Schema } from '@/api/client';
import { send } from '@/api/query';
import { useTelegram } from '@/api/telegram';
import { t } from '@/i18n';
import { formatDayMonth, formatNumber } from '@/i18n/format';
import { launch } from '@/telegram';
import { Button } from '@/ui/button';
import { ask, useAction } from '@/ui/overlays';
import { Chip, Load, Sheet, useFilters } from '@/ui/page';
import { reasonOf, signed } from '@/pages/coins/coins';
import { Picture } from '@/pages/coins/shop';
import { FamilyFrame } from './frame';

type Shop = Schema['FamilyCoins'];

/** The small shop of one student. */
export function FamilyShopPage() {
  const id = useFilters().get('student');
  const signedIn = useTelegram();
  const query = $api.useQuery(
    'get',
    '/family/students/{student_id}/coins',
    { params: { path: { student_id: id } } },
    { enabled: signedIn.isSuccess && Boolean(id) },
  );
  if (!launch || !id || (signedIn.data && !signedIn.data.family))
    return <Navigate to="/tg" replace />;
  return (
    <FamilyFrame>
      <Link className="family__back" to={`/family?student=${id}`}>
        <ArrowLeft aria-hidden />
        {t('action.back')}
      </Link>
      <h1>{t('menu.shop')}</h1>
      <Load query={signedIn}>
        {() => <Load query={query}>{(shop) => <Shelf studentId={id} shop={shop} />}</Load>}
      </Load>
    </FamilyFrame>
  );
}

function Shelf({ studentId, shop }: { studentId: string; shop: Shop }) {
  const { run, isBusy } = useAction();
  const { balance, prizes, orders, entries } = shop;

  async function order({ id, name, price }: Shop['prizes'][number]) {
    const isSure = await ask({
      title: t('shop.orderSure', { name }),
      text: t('shop.orderText', {
        count: formatNumber(price),
        rest: formatNumber(balance - price),
      }),
      action: t('shop.order'),
    });
    if (!isSure) return;
    const params = { path: { student_id: studentId } };
    await run(
      () =>
        send(api.POST('/family/students/{student_id}/prize-orders', { params, body: { prize_id: id } })),
      t('shop.ordered'),
    );
  }

  async function cancel(order_id: string) {
    const params = { path: { student_id: studentId, order_id } };
    await run(
      () =>
        send(api.POST('/family/students/{student_id}/prize-orders/{order_id}/cancel', { params })),
      t('shop.cancelled'),
    );
  }

  return (
    <>
      <section className="sheet family__coins">
        <Coins aria-hidden />
        <p>
          <strong className="big-number">{t('coins.count', { count: formatNumber(balance) })}</strong>
          <span className="muted">{t('shop.howToEarn')}</span>
        </p>
      </section>
      {orders.length > 0 && (
        <Sheet title={t('shop.orders')}>
          <ul className="family__rows">
            {orders.map(({ id, name, status, created_at }) => (
              <li key={id}>
                <span>
                  {name}
                  <small>{formatDayMonth(created_at)}</small>
                </span>
                {status === 'new' ? (
                  <Button size="small" isBusy={isBusy} onClick={() => cancel(id)}>
                    {t('shop.cancel')}
                  </Button>
                ) : (
                  <Chip tone={status === 'given' ? 'good' : 'off'}>{t(`orderStatus.${status}`)}</Chip>
                )}
              </li>
            ))}
          </ul>
          {orders.some(({ status }) => status === 'new') && (
            <p className="muted family__note">{t('shop.takeAtDesk')}</p>
          )}
        </Sheet>
      )}
      <Sheet title={t('shop.prizes')}>
        {prizes.length ? (
          <ul className="family__shelf">
            {prizes.map((prize) => {
              const missing = prize.price - balance;
              return (
                <li key={prize.id}>
                  <Picture prize={prize} />
                  <strong>{prize.name}</strong>
                  <span>{t('coins.count', { count: formatNumber(prize.price) })}</span>
                  {missing > 0 ? (
                    <small>{t('shop.missing', { count: formatNumber(missing) })}</small>
                  ) : (
                    <Button
                      size="small"
                      variant="primary"
                      isBusy={isBusy}
                      onClick={() => order(prize)}
                    >
                      {t('shop.order')}
                    </Button>
                  )}
                </li>
              );
            })}
          </ul>
        ) : (
          <p className="muted">{t('shop.emptyShelf')}</p>
        )}
      </Sheet>
      {entries.length > 0 && (
        <Sheet title={t('coins.history')}>
          <ul className="family__rows">
            {entries.map((entry) => (
              <li key={entry.id}>
                <span>
                  {reasonOf(entry)}
                  <small>{formatDayMonth(entry.created_at)}</small>
                </span>
                <span className="number">{signed(entry.amount)}</span>
              </li>
            ))}
          </ul>
        </Sheet>
      )}
    </>
  );
}
