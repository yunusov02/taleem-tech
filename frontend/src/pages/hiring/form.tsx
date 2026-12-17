import { useEffect, useState } from 'react';
import { useParams } from 'react-router';
import { $api, api, type Schema } from '@/api/client';
import { hasCode } from '@/api/problem';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { formatPhone } from '@/i18n/format';
import { FamilyFrame } from '@/pages/family/frame';
import {
  FormBody,
  orNull,
  PhoneField,
  TextAreaField,
  TextField,
  TrapField,
  useForm,
} from '@/ui/form';
import { Facts, Load } from '@/ui/page';

/** Where the link of a vacancy leads: whom the centre is looking for, and a form. */
export function VacancyFormPage() {
  const { code = '' } = useParams();
  const params = { path: { code } };
  const query = $api.useQuery('get', '/vacancy-forms/{code}', { params });
  return (
    <FamilyFrame>
      {hasCode(query.error, 'link_closed') ? (
        <section className="sheet">{t('vacancy.closedText')}</section>
      ) : (
        <Load query={query}>{(vacancy) => <Vacancy code={code} vacancy={vacancy} />}</Load>
      )}
    </FamilyFrame>
  );
}

function Vacancy({ code, vacancy }: { code: string; vacancy: Schema['VacancyForm'] }) {
  const { centre, title, description, pay, branch, phone } = vacancy;
  const [sent, setSent] = useState<string | null>(null);
  useEffect(() => {
    document.title = `${title} — ${centre}`;
  }, [title, centre]);
  return (
    <>
      <h1>{title}</h1>
      <section className="sheet vacancy">
        <Facts
          rows={[
            [t('vacancy.centre'), centre],
            [t('common.branch'), branch],
            [t('vacancy.pay'), pay],
          ]}
        />
        {description && <p className="long-text">{description}</p>}
      </section>
      <section className="sheet family__notice family__notice--wide">
        {sent ? (
          <div role="status">
            <h2>{t('vacancy.sent')}</h2>
            <p>{t('vacancy.sentText', { phone: formatPhone(sent) })}</p>
          </div>
        ) : (
          <>
            <h2>{t('vacancy.apply')}</h2>
            <Form code={code} onSent={setSent} />
          </>
        )}
        {phone && (
          <p>
            {t('apply.call')} <a href={`tel:${phone}`}>{formatPhone(phone)}</a>
          </p>
        )}
      </section>
    </>
  );
}

function Form({ code, onSent }: { code: string; onSent: (phone: string) => void }) {
  const form = useForm(
    { name: '', phone_number: '', about: '', website: '' },
    async ({ about, ...values }) => {
      const body = { ...values, about: orNull(about) };
      await send(api.POST('/vacancy-forms/{code}', { params: { path: { code } }, body }));
      onSent(values.phone_number);
    },
  );
  return (
    <FormBody form={form} action={t('vacancy.send')}>
      <TextField
        form={form}
        name="name"
        label={t('candidate.name')}
        minLength={2}
        maxLength={150}
        autoComplete="name"
      />
      <PhoneField form={form} name="phone_number" label={t('common.phone')} />
      <TextAreaField
        form={form}
        name="about"
        label={t('candidate.aboutYou')}
        hint={t('candidate.aboutHint')}
        rows={4}
        isOptional
      />
      <TrapField form={form} />
    </FormBody>
  );
}
