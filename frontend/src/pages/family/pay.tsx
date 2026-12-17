import { useState } from 'react';
import { api, type Schema } from '@/api/client';
import { send } from '@/api/query';
import { language, t } from '@/i18n';
import { openOutside } from '@/telegram';
import { Button } from '@/ui/button';
import { FormBody, MoneyField, plainNumber, useForm } from '@/ui/form';

type Page = Schema['FamilyPage'];

/** The debt is suggested, or the next part of it; any other amount can be typed: many pay for months ahead. */
export function Pay({ studentId, page }: { studentId: string; page: Page }) {
  const [links, setLinks] = useState<Schema['PayLink'][] | null>(null);
  const debt = Number(page.balance) < 0 ? plainNumber(page.balance.replace('-', '')) : '';
  const plan = page.instalments;
  const part = plan && plainNumber(plan.state === 'late' ? plan.late : plan.next_amount);
  const form = useForm({ amount: part || debt }, async ({ amount }) => {
    const answer = await send(
      api.GET('/family/students/{student_id}/pay-links', {
        params: { path: { student_id: studentId }, query: { amount, language: language === 'ru' ? 'ru' : 'uz' } },
      }),
    );
    setLinks(answer);
  });

  if (!links)
    return (
      <FormBody form={form} action={t('family.pay')}>
        <MoneyField form={form} name="amount" label={t('payment.amount')} />
      </FormBody>
    );
  return (
    <div className="family__pay">
      <p>{t('family.payWhere')}</p>
      {links.map(({ provider, url }) =>
        url ? (
          <a
            key={provider}
            className="button button--primary"
            href={url}
            target="_blank"
            rel="noreferrer"
            onClick={(event) => {
              if (openOutside(url)) event.preventDefault();
            }}
          >
            {t(`method.${provider}`)}
          </a>
        ) : (
          <p key={provider}>
            {t('family.payCode', { name: t(`method.${provider}`) })} <strong>{page.code}</strong>
          </p>
        ),
      )}
      <p className="muted">{t('family.paySoon')}</p>
      <Button onClick={() => setLinks(null)}>{t('family.payOther')}</Button>
    </div>
  );
}
