import { Plus } from 'lucide-react';
import { useState } from 'react';
import { $api, api, type Schema } from '@/api/client';
import { useCan } from '@/api/me';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { formatDate, startOfMonth, today } from '@/i18n/format';
import { Button } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import { FormBody, MoneyField, orNull, SelectField, TextField, toOptions, useForm } from '@/ui/form';
import { Menu } from '@/ui/menu';
import { ask, toast, useAction } from '@/ui/overlays';
import { Chip, Load, Sheet } from '@/ui/page';
import { isPercent, KINDS, ruleText, type Kind } from './rule-text';

type Rule = Schema['SalaryRuleRead'];

/** How this person is paid. Several rules work together. */
export function SalaryRules({ staffId }: { staffId: string }) {
  const canManage = useCan()('payroll.manage');
  const { run } = useAction();
  const [opened, setOpened] = useState<Rule | 'new' | null>(null);
  const query = $api.useQuery('get', '/staff/{staff_id}/salary-rules', {
    params: { path: { staff_id: staffId } },
  });
  const close = () => setOpened(null);

  async function remove(rule: Rule) {
    const isSure = await ask({
      title: t('salary.deleteSure'),
      text: t('salary.deleteText'),
      action: t('action.delete'),
      isDangerous: true,
    });
    if (isSure)
      run(
        () =>
          send(
            api.DELETE('/salary-rules/{salary_rule_id}', {
              params: { path: { salary_rule_id: rule.id } },
            }),
          ),
        t('common.deleted'),
      );
  }

  return (
    <Sheet
      title={t('salary.title')}
      actions={
        canManage && (
          <Button size="small" icon={Plus} onClick={() => setOpened('new')}>
            {t('salary.add')}
          </Button>
        )
      }
    >
      <Load query={query}>
        {(rules) =>
          rules.length ? (
            <ul className="pay-rules">
              {rules.map((rule) => {
                const isOver = !!rule.valid_to && rule.valid_to < today();
                return (
                  <li key={rule.id} data-over={isOver || undefined}>
                    <div>
                      {ruleText(rule)}
                      <small>
                        {rule.group?.name ??
                          (rule.kind === 'fixed' ? '' : t('salary.allGroups'))}{' '}
                        {rule.valid_to
                          ? t('salary.between', {
                              from: formatDate(rule.valid_from),
                              to: formatDate(rule.valid_to),
                            })
                          : t('salary.since', { from: formatDate(rule.valid_from) })}
                      </small>
                    </div>
                    {isOver && <Chip tone="off">{t('salary.over')}</Chip>}
                    {canManage && (
                      <Menu
                        label={t('action.manage')}
                        actions={[
                          { label: t('salary.end'), onSelect: () => setOpened(rule) },
                          {
                            label: t('action.delete'),
                            isDangerous: true,
                            onSelect: () => remove(rule),
                          },
                        ]}
                      />
                    )}
                  </li>
                );
              })}
            </ul>
          ) : (
            <p className="muted">{t('salary.empty')}</p>
          )
        }
      </Load>
      {opened === 'new' && <RuleDialog staffId={staffId} onClose={close} />}
      {opened && opened !== 'new' && <EndDialog rule={opened} onClose={close} />}
    </Sheet>
  );
}

function RuleDialog({ staffId, onClose }: { staffId: string; onClose: () => void }) {
  const groups = $api.useQuery('get', '/groups', {
    params: { query: { teacher_id: staffId, limit: 100 } },
  }).data?.items;
  const form = useForm(
    { kind: 'percent' as Kind, value: '', group_id: '', valid_from: startOfMonth(today()) },
    async ({ group_id, ...values }) => {
      await send(
        api.POST('/staff/{staff_id}/salary-rules', {
          params: { path: { staff_id: staffId } },
          body: { ...values, group_id: orNull(group_id) },
        }),
      );
      toast(t('salary.added'));
      onClose();
    },
  );
  const { kind } = form.values;
  return (
    <Dialog title={t('salary.add')} onClose={onClose}>
      <FormBody form={form} action={t('salary.add')} onCancel={onClose}>
        <SelectField
          form={form}
          name="kind"
          label={t('salary.kind')}
          hint={t(`salaryHint.${kind}`)}
          options={KINDS.map((value) => ({ value, label: t(`salaryKind.${value}`) }))}
        />
        <MoneyField
          form={form}
          name="value"
          label={t(isPercent(kind) ? 'salary.percent' : 'salary.sum')}
          autoFocus
        />
        {!!groups?.length && (
          <SelectField
            form={form}
            name="group_id"
            label={t('salary.group')}
            hint={t('salary.groupHint')}
            options={toOptions(groups)}
            empty={t('salary.allGroups')}
          />
        )}
        <TextField form={form} name="valid_from" type="date" label={t('salary.from')} />
      </FormBody>
    </Dialog>
  );
}

/** A rule is not edited: past months keep the numbers they were paid by. */
function EndDialog({ rule, onClose }: { rule: Rule; onClose: () => void }) {
  const form = useForm({ valid_to: rule.valid_to ?? today() }, async (body) => {
    await send(
      api.PATCH('/salary-rules/{salary_rule_id}', {
        params: { path: { salary_rule_id: rule.id } },
        body,
      }),
    );
    toast(t('common.saved'));
    onClose();
  });
  return (
    <Dialog title={t('salary.end')} onClose={onClose}>
      <p className="muted">{t('salary.endText')}</p>
      <FormBody form={form} action={t('salary.end')} onCancel={onClose}>
        <TextField
          form={form}
          name="valid_to"
          type="date"
          min={rule.valid_from}
          label={t('salary.lastDay')}
        />
      </FormBody>
    </Dialog>
  );
}
