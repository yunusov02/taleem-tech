import { useState } from 'react';
import { Link } from 'react-router';
import { $api, api, type Schema } from '@/api/client';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { formatMoment, formatNumber } from '@/i18n/format';
import { Button } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import { ask, toast, useAction } from '@/ui/overlays';
import { Chip, Empty, Load } from '@/ui/page';
import { problem } from '@/api/problem';

type Order = Schema['OrderRead'] & { student?: Schema['Reference'] };

const TONE = { new: 'info', given: 'good', cancelled: 'off' } as const;

/** What was ordered, with what can be done about it. */
export function OrderRows({ rows }: { rows: Order[] }) {
  const { run, isBusy } = useAction();

  async function cancel({ id, name, price }: Order) {
    const isSure = await ask({
      title: t('shop.cancelSure', { name }),
      text: t('shop.cancelText', { count: formatNumber(price) }),
      action: t('shop.cancel'),
      isDangerous: true,
    });
    if (!isSure) return;
    const params = { path: { order_id: id } };
    await run(() => send(api.POST('/prize-orders/{order_id}/cancel', { params })), t('shop.cancelled'));
  }

  return (
    <ul className="places">
      {rows.map((order) => (
        <li key={order.id}>
          <div className="places__text">
            <span>
              <strong>{order.name}</strong>
              {order.status !== 'new' && (
                <Chip tone={TONE[order.status]}>{t(`orderStatus.${order.status}`)}</Chip>
              )}
            </span>
            {order.student && (
              <Link to={`/students/${order.student.id}?tab=coins`}>{order.student.name}</Link>
            )}
            <small>
              {t('coins.count', { count: formatNumber(order.price) })},{' '}
              {formatMoment(order.created_at)}
            </small>
          </div>
          {order.status === 'new' && (
            <div className="row-actions">
              <Button
                size="small"
                variant="primary"
                isBusy={isBusy}
                onClick={() =>
                  run(
                    () =>
                      send(
                        api.POST('/prize-orders/{order_id}/give', {
                          params: { path: { order_id: order.id } },
                        }),
                      ),
                    t('shop.handedOver'),
                  )
                }
              >
                {t('shop.handOver')}
              </Button>
              <Button size="small" disabled={isBusy} onClick={() => cancel(order)}>
                {t('shop.cancel')}
              </Button>
            </div>
          )}
        </li>
      ))}
    </ul>
  );
}

/** The student stands at the desk and points at a prize. */
export function OrderDialog({
  student,
  balance,
  onClose,
}: {
  student: { id: string; name: string };
  balance: number;
  onClose: () => void;
}) {
  const [failure, setFailure] = useState<string | null>(null);
  const [isBusy, setBusy] = useState(false);
  const query = $api.useQuery('get', '/prizes', {
    params: { query: { is_active: true, limit: 100 } },
  });

  async function order(prize_id: string) {
    setBusy(true);
    setFailure(null);
    try {
      await send(api.POST('/prize-orders', { body: { student_id: student.id, prize_id } }));
      toast(t('shop.ordered'));
      onClose();
    } catch (error) {
      setFailure(problem(error));
      setBusy(false);
    }
  }

  return (
    <Dialog title={t('coins.order')} onClose={onClose}>
      <p className="muted">{t('shop.has', { name: student.name, count: formatNumber(balance) })}</p>
      {failure && (
        <p className="form-error" role="alert">
          {failure}
        </p>
      )}
      <Load query={query}>
        {({ items }) =>
          items.length ? (
            <ul className="places places--inside">
              {items.map((prize) => (
                <li key={prize.id}>
                  <div className="places__text">
                    <span>
                      <strong>{prize.name}</strong>
                    </span>
                    <small>{t('coins.count', { count: formatNumber(prize.price) })}</small>
                  </div>
                  {prize.stock === 0 ? (
                    <Chip tone="off">{t('shop.over')}</Chip>
                  ) : prize.price > balance ? (
                    <small>{t('shop.missing', { count: formatNumber(prize.price - balance) })}</small>
                  ) : (
                    <Button size="small" disabled={isBusy} onClick={() => order(prize.id)}>
                      {t('shop.choose')}
                    </Button>
                  )}
                </li>
              ))}
            </ul>
          ) : (
            <Empty text={t('shop.noPrizes')} />
          )
        }
      </Load>
    </Dialog>
  );
}
