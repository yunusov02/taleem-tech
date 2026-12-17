import { keepPreviousData } from '@tanstack/react-query';
import { Gift, ImageUp, Pencil, Plus, Trash2 } from 'lucide-react';
import { useRef, useState } from 'react';
import { $api, api, type Schema } from '@/api/client';
import { useBranch } from '@/api/lists';
import { useCan } from '@/api/me';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { formatNumber } from '@/i18n/format';
import { Button } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import { CheckField, FormBody, TextField, useForm } from '@/ui/form';
import { Menu } from '@/ui/menu';
import { ask, toast, useAction } from '@/ui/overlays';
import { Chip, Empty, Load, Page, Pager, Segments, Sheet, useFilters } from '@/ui/page';
import { asFile, makeSmall } from '@/ui/picture';
import { OrderRows } from './orders';

type Prize = Schema['PrizeRead'];

const TABS = [
  { value: 'orders', text: 'shop.orders', needs: 'students.manage', View: Orders },
  { value: 'prizes', text: 'shop.prizes', needs: ['students.manage', 'settings.manage'], View: Prizes },
] as const;

export function ShopPage() {
  const can = useCan();
  const filters = useFilters();
  const tabs = TABS.filter(({ needs }) => can(needs));
  const shown = tabs.find(({ value }) => value === filters.get('tab')) ?? tabs[0];
  if (!shown) return null;
  return (
    <Page title={t('menu.shop')}>
      {tabs.length > 1 && (
        <div className="filters">
          <Segments
            label={t('menu.shop')}
            value={shown.value}
            options={tabs.map(({ value, text }) => ({ value, label: t(text) }))}
            onChange={(tab) => filters.set({ tab })}
          />
        </div>
      )}
      <shown.View />
    </Page>
  );
}

// --- orders ---------------------------------------------------------------

const STATUSES = ['new', 'given', 'cancelled'] as const;

function Orders() {
  const filters = useFilters();
  const branch_id = useBranch();
  const status = STATUSES.find((value) => value === filters.get('status')) ?? 'new';
  const query = $api.useQuery(
    'get',
    '/prize-orders',
    { params: { query: { status, branch_id, ...filters.paging } } },
    { placeholderData: keepPreviousData },
  );
  return (
    <Sheet
      isFlush
      title={
        <Segments
          label={t('common.status')}
          value={status}
          options={STATUSES.map((value) => ({ value, label: t(`orderStatus.${value}`) }))}
          onChange={(value) => filters.set({ status: value })}
        />
      }
    >
      <Load query={query}>
        {({ items, total }) =>
          items.length ? (
            <>
              <OrderRows rows={items} />
              <Pager total={total} filters={filters} />
            </>
          ) : (
            <Empty text={t(status === 'new' ? 'shop.noNewOrders' : 'shop.noOrders')} />
          )
        }
      </Load>
    </Sheet>
  );
}

// --- prizes ---------------------------------------------------------------

function Prizes() {
  const canManage = useCan()('settings.manage');
  const { run } = useAction();
  const [opened, setOpened] = useState<Prize | 'new' | null>(null);
  const query = $api.useQuery('get', '/prizes', { params: { query: { limit: 100 } } });

  async function remove({ id, name }: Prize) {
    const isSure = await ask({
      title: t('common.deleteSure', { name }),
      text: t('shop.deleteText'),
      action: t('action.delete'),
      isDangerous: true,
    });
    if (!isSure) return;
    const params = { path: { prize_id: id } };
    await run(() => send(api.DELETE('/prizes/{prize_id}', { params })), t('common.deleted'));
  }

  const add = canManage && (
    <Button variant="primary" icon={Plus} onClick={() => setOpened('new')}>
      {t('shop.add')}
    </Button>
  );
  return (
    <>
      <Load query={query}>
        {({ items }) =>
          items.length ? (
            <>
              {add && <p className="shop__add">{add}</p>}
              <ul className="shop">
                {items.map((prize) => (
                  <li key={prize.id} className="prize" data-off={!prize.is_active || undefined}>
                    <Picture prize={prize} />
                    <div className="prize__text">
                      <strong>{prize.name}</strong>
                      <span>{t('coins.count', { count: formatNumber(prize.price) })}</span>
                      <small>
                        {prize.stock === null
                          ? t('shop.always')
                          : prize.stock === 0
                            ? t('shop.over')
                            : t('shop.left', { count: prize.stock })}
                      </small>
                      {!prize.is_active && <Chip tone="off">{t('shop.hidden')}</Chip>}
                    </div>
                    {canManage && (
                      <Menu
                        label={`${t('action.manage')}: ${prize.name}`}
                        actions={[
                          {
                            label: t('action.edit'),
                            icon: Pencil,
                            onSelect: () => setOpened(prize),
                          },
                          {
                            label: t('action.delete'),
                            icon: Trash2,
                            isDangerous: true,
                            onSelect: () => remove(prize),
                          },
                        ]}
                      />
                    )}
                  </li>
                ))}
              </ul>
            </>
          ) : (
            <Sheet>
              <Empty text={t('shop.noPrizes')}>{add}</Empty>
            </Sheet>
          )
        }
      </Load>
      {opened && (
        <PrizeDialog prize={opened === 'new' ? undefined : opened} onClose={() => setOpened(null)} />
      )}
    </>
  );
}

export function Picture({ prize }: { prize: Pick<Prize, 'picture_url'> }) {
  return prize.picture_url ? (
    <img className="prize__picture" src={prize.picture_url} alt="" loading="lazy" />
  ) : (
    <span className="prize__picture" aria-hidden>
      <Gift />
    </span>
  );
}

const LIMITS = { width: 480, height: 480 };

function PrizeDialog({ prize, onClose }: { prize?: Prize; onClose: () => void }) {
  const input = useRef<HTMLInputElement>(null);
  // Nothing is sent until the whole form is saved.
  const [picture, setPicture] = useState<{ content: Blob; url: string } | 'none' | null>(null);
  const shown = picture === 'none' ? null : (picture?.url ?? prize?.picture_url ?? null);

  async function choose(file: File) {
    try {
      const content = await makeSmall(file, LIMITS, 'image/jpeg');
      setPicture({ content, url: URL.createObjectURL(content) });
    } catch {
      toast(t('error.not_a_picture'), true);
    }
  }

  const form = useForm(
    {
      name: prize?.name ?? '',
      price: prize ? String(prize.price) : '',
      stock: prize?.stock === null || !prize ? '' : String(prize.stock),
      is_active: prize?.is_active ?? true,
    },
    async ({ name, price, stock, is_active }) => {
      const body = { name, price: Number(price), stock: stock ? Number(stock) : null, is_active };
      const saved = prize
        ? await send(
            api.PATCH('/prizes/{prize_id}', { params: { path: { prize_id: prize.id } }, body }),
          )
        : await send(api.POST('/prizes', { body }));
      const params = { path: { prize_id: saved.id } };
      if (picture === 'none') {
        if (prize?.picture_url) await send(api.DELETE('/prizes/{prize_id}/picture', { params }));
      } else if (picture) {
        await send(api.PUT('/prizes/{prize_id}/picture', { params, ...asFile(picture.content) }));
      }
      toast(t('common.saved'));
      onClose();
    },
  );
  return (
    <Dialog title={prize?.name ?? t('shop.add')} onClose={onClose}>
      <FormBody form={form} action={t('action.save')} onCancel={onClose}>
        <div className="prize-form__picture">
          <Picture prize={{ picture_url: shown }} />
          <div>
            <Button icon={ImageUp} onClick={() => input.current?.click()}>
              {t(shown ? 'shop.changePicture' : 'shop.choosePicture')}
            </Button>
            {shown && (
              <Button variant="quiet" icon={Trash2} onClick={() => setPicture('none')}>
                {t('shop.removePicture')}
              </Button>
            )}
          </div>
          <input
            ref={input}
            type="file"
            hidden
            aria-label={t('shop.choosePicture')}
            accept="image/*"
            onChange={(event) => {
              const file = event.target.files?.[0];
              event.target.value = ''; // the same file may be chosen again
              if (file) void choose(file);
            }}
          />
        </div>
        <TextField form={form} name="name" label={t('common.name')} maxLength={100} />
        <div className="form-row">
          <TextField form={form} name="price" label={t('shop.price')} inputMode="numeric" />
          <TextField
            form={form}
            name="stock"
            label={t('shop.stock')}
            hint={t('shop.stockHint')}
            inputMode="numeric"
            isOptional
          />
        </div>
        <CheckField form={form} name="is_active" label={t('shop.isShown')} />
      </FormBody>
    </Dialog>
  );
}
