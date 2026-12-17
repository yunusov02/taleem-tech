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
import { Load } from '@/ui/page';

/** Where the link of an advertisement leads: leave a number, and the centre calls. */
export function ApplyPage() {
  const { code = '' } = useParams();
  const params = { path: { code } };
  const query = $api.useQuery('get', '/applications/{code}', { params });
  return (
    <FamilyFrame>
      {hasCode(query.error, 'link_closed') ? (
        <section className="sheet">{t('error.link_closed')}</section>
      ) : (
        <Load query={query}>{(form) => <Apply code={code} form={form} />}</Load>
      )}
    </FamilyFrame>
  );
}

function Apply({ code, form: { centre, course, phone } }: { code: string; form: Schema['FormRead'] }) {
  const [sent, setSent] = useState<string | null>(null);
  useEffect(() => {
    document.title = centre;
  }, [centre]);
  return (
    <>
      <h1>{centre}</h1>
      <section className="sheet family__notice family__notice--wide">
        {sent ? (
          <div role="status">
            <h2>{t('apply.sent')}</h2>
            <p>{t('apply.sentText', { phone: formatPhone(sent) })}</p>
          </div>
        ) : (
          <>
            <div>
              <h2>{course ? t('apply.course', { course }) : t('apply.title')}</h2>
              <p>{t('apply.text')}</p>
            </div>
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
    { name: '', phone_number: '', comment: '', website: '' },
    async ({ comment, ...values }) => {
      const body = { ...values, comment: orNull(comment) };
      await send(api.POST('/applications/{code}', { params: { path: { code } }, body }));
      onSent(values.phone_number);
    },
  );
  return (
    <FormBody form={form} action={t('apply.send')}>
      <TextField
        form={form}
        name="name"
        label={t('landing.name')}
        minLength={2}
        maxLength={100}
        autoComplete="name"
      />
      <PhoneField form={form} name="phone_number" label={t('common.phone')} />
      <TextAreaField
        form={form}
        name="comment"
        label={t('landing.comment')}
        rows={2}
        isOptional
      />
      <TrapField form={form} />
    </FormBody>
  );
}
