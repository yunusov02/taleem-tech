import { Plus } from 'lucide-react';
import { useState } from 'react';
import { $api, api, type Schema } from '@/api/client';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { formatDate, formatMoney, formatNumber, today } from '@/i18n/format';
import { Button } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import {
  CheckField,
  ChoiceField,
  FormBody,
  MoneyField,
  orNull,
  plainNumber,
  TextField,
  useForm,
} from '@/ui/form';
import { Menu } from '@/ui/menu';
import { ask, toast, useAction } from '@/ui/overlays';
import { Chip, Empty, Load, Sheet } from '@/ui/page';
import { Table } from '@/ui/table';

type Rule = Schema['DiscountRuleRead'];
type Reason = Schema['DiscountReason'];

const REASONS: Reason[] = ['sibling', 'prepayment', 'promo'];

export function DiscountSettings() {
  const { run } = useAction();
  const [opened, setOpened] = useState<Rule | 'new' | null>(null);
  const query = $api.useQuery('get', '/discount-rules');

  async function remove({ id, name }: Rule) {
    const isSure = await ask({
      title: t('common.deleteSure', { name }),
      text: t('rule.deleteText'),
      action: t('action.delete'),
      isDangerous: true,
    });
    if (!isSure) return;
    const params = { path: { discount_rule_id: id } };
    await run(
      () => send(api.DELETE('/discount-rules/{discount_rule_id}', { params })),
      t('common.deleted'),
    );
  }

  return (
    <Sheet
      isFlush
      title={t('settings.discounts')}
      actions={
        <Button size="small" icon={Plus} onClick={() => setOpened('new')}>
          {t('rule.new')}
        </Button>
      }
    >
      <Load query={query}>
        {(rules) =>
          rules.length ? (
            <Table
              rows={rules}
              rowKey={(row) => row.id}
              columns={[
                {
                  title: t('common.name'),
                  cell: (row) => (
                    <>
                      {row.name}
                      <small className="cell-note">{describe(row)}</small>
                    </>
                  ),
                },
                { title: t('enroll.discountValue'), cell: sizeOf },
                {
                  title: t('rule.used'),
                  cell: ({ used, max_uses }) =>
                    max_uses === null
                      ? t('rule.students', { count: used })
                      : t('rule.usedOf', { used, max: max_uses }),
                },
                {
                  title: t('common.status'),
                  cell: (row) =>
                    row.is_active && (row.ends_on ?? today()) >= today() ? (
                      <Chip tone="good">{t('rule.on')}</Chip>
                    ) : (
                      <Chip tone="off">{t('rule.off')}</Chip>
                    ),
                },
                {
                  title: t('common.actions'),
                  cell: (row) => (
                    <Menu
                      label={t('action.manage')}
                      actions={[
                        { label: t('action.edit'), onSelect: () => setOpened(row) },
                        {
                          label: t('action.delete'),
                          isDangerous: true,
                          onSelect: () => remove(row),
                        },
                      ]}
                    />
                  ),
                },
              ]}
            />
          ) : (
            <Empty text={t('rule.empty')} />
          )
        }
      </Load>
      {opened !== null && (
        <RuleDialog
          rule={opened === 'new' ? undefined : opened}
          hasSiblings={!!query.data?.some(({ reason }) => reason === 'sibling')}
          onClose={() => setOpened(null)}
        />
      )}
    </Sheet>
  );
}

function sizeOf({ kind, value }: Rule): string {
  return kind === 'percent' ? `${formatNumber(value)}%` : formatMoney(value);
}

/** Who gets it, in one line. */
function describe(rule: Rule): string {
  if (rule.reason === 'sibling')
    return t(rule.for_everyone ? 'rule.siblingsAll' : 'rule.siblingsNext');
  if (rule.reason === 'prepayment') return t('rule.paidAhead', { count: rule.months ?? 0 });
  return [
    t('rule.byCode', { code: rule.code ?? '' }),
    rule.months && t('rule.lasts', { count: rule.months }),
    rule.ends_on && t('enroll.discountUntilDay', { day: formatDate(rule.ends_on) }),
  ]
    .filter(Boolean)
    .join(', ');
}

function RuleDialog({
  rule,
  hasSiblings,
  onClose,
}: {
  rule?: Rule;
  hasSiblings: boolean;
  onClose: () => void;
}) {
  const reasons = REASONS.filter((reason) => reason !== 'sibling' || !hasSiblings);
  const form = useForm(
    {
      reason: rule?.reason ?? reasons[0] ?? ('promo' as Reason),
      name: rule?.name ?? '',
      kind: rule?.kind ?? ('percent' as Schema['DiscountKind']),
      value: plainNumber(rule?.value),
      starts_on: rule?.starts_on ?? today(),
      for_everyone: rule?.for_everyone ?? false,
      months: rule?.months ? String(rule.months) : '',
      code: rule?.code ?? '',
      ends_on: rule?.ends_on ?? '',
      max_uses: rule?.max_uses ? String(rule.max_uses) : '',
      is_active: rule?.is_active ?? true,
    },
    async ({ reason, code, ...values }) => {
      const isPromo = reason === 'promo';
      const body = {
        ...values,
        name: values.name || t(`discountReason.${reason}`),
        for_everyone: reason === 'sibling' && values.for_everyone,
        months: reason !== 'sibling' && values.months ? Number(values.months) : null,
        ends_on: isPromo ? orNull(values.ends_on) : null,
        max_uses: isPromo && values.max_uses ? Number(values.max_uses) : null,
      };
      await send(
        rule
          ? api.PATCH('/discount-rules/{discount_rule_id}', {
              params: { path: { discount_rule_id: rule.id } },
              body,
            })
          : api.POST('/discount-rules', {
              body: { ...body, reason, code: isPromo ? code : null },
            }),
      );
      toast(t(rule ? 'common.saved' : 'common.added'));
      onClose();
    },
  );
  const { reason, kind } = form.values;
  return (
    <Dialog title={rule?.name ?? t('rule.new')} onClose={onClose}>
      <FormBody form={form} action={t(rule ? 'action.save' : 'action.add')} onCancel={onClose}>
        {!rule && (
          <ChoiceField
            form={form}
            name="reason"
            label={t('rule.reason')}
            options={reasons.map((value) => ({ value, label: t(`discountReason.${value}`) }))}
          />
        )}
        <p className="muted">{t(`rule.about.${reason}`)}</p>
        {reason === 'promo' && !rule && (
          <TextField
            form={form}
            name="code"
            label={t('rule.code')}
            hint={t('rule.codeHint')}
            minLength={3}
            maxLength={30}
            pattern="[A-Za-z0-9\-]+"
            autoCapitalize="characters"
          />
        )}
        <TextField
          form={form}
          name="name"
          label={t('common.name')}
          hint={t('rule.nameHint')}
          maxLength={100}
          isOptional
        />
        <ChoiceField
          form={form}
          name="kind"
          label={t('ledger.discount')}
          options={(['percent', 'amount'] as const).map((value) => ({
            value,
            label: t(`discountKind.${value}`),
          }))}
        />
        <MoneyField
          form={form}
          name="value"
          label={t('enroll.discountValue')}
          hint={t(kind === 'percent' ? 'rule.percentHint' : 'rule.amountHint')}
        />
        {reason === 'sibling' && (
          <CheckField form={form} name="for_everyone" label={t('rule.forEveryone')} />
        )}
        {reason !== 'sibling' && (
          <TextField
            form={form}
            name="months"
            type="number"
            min={1}
            max={24}
            label={t(reason === 'promo' ? 'rule.monthsLasts' : 'rule.monthsAhead')}
            hint={reason === 'promo' ? t('rule.monthsHint') : undefined}
            isOptional={reason === 'promo'}
          />
        )}
        {reason === 'promo' && (
          <div className="form-row">
            <TextField
              form={form}
              name="ends_on"
              type="date"
              label={t('rule.endsOn')}
              min={form.values.starts_on}
              isOptional
            />
            <TextField
              form={form}
              name="max_uses"
              type="number"
              min={1}
              label={t('rule.maxUses')}
              isOptional
            />
          </div>
        )}
        {rule && <CheckField form={form} name="is_active" label={t('rule.on')} />}
      </FormBody>
    </Dialog>
  );
}
