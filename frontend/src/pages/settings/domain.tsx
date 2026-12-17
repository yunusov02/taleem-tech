import { Globe, RotateCw, Unplug } from 'lucide-react';
import { $api, api, type Schema } from '@/api/client';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { formatMoment } from '@/i18n/format';
import { Button } from '@/ui/button';
import { FormBody, TextField, useForm } from '@/ui/form';
import { LinkLine } from '@/ui/link-line';
import { ask, useAction } from '@/ui/overlays';
import { Chip, Load, Sheet, type Tone } from '@/ui/page';

type Domain = Schema['DomainRead'];

const TONES: Record<Domain['state'], Tone> = {
  waiting_dns: 'warn',
  waiting_certificate: 'info',
  live: 'good',
};

/** The centre under its own name: ustoz.uz instead of tizm.qtest.uz. */
export function DomainSheet() {
  const query = $api.useQuery(
    'get',
    '/centre/domain',
    {},
    { refetchInterval: ({ state }) => (isWaiting(state.data) ? 20_000 : false) },
  );
  return (
    <Sheet title={t('domain.title')}>
      <Load query={query}>
        {(domain) => (domain ? <Chosen domain={domain} /> : <Choice />)}
      </Load>
    </Sheet>
  );
}

const isWaiting = (domain?: Domain | null) => Boolean(domain && domain.state !== 'live');

function Choice() {
  const form = useForm({ name: '' }, async ({ name }) => {
    await send(api.PUT('/centre/domain', { body: { name } }));
  });
  return (
    <>
      <p className="muted sheet__intro">{t('domain.text')}</p>
      <FormBody form={form} action={t('domain.choose')}>
        <TextField
          form={form}
          name="name"
          label={t('domain.name')}
          hint={t('domain.nameHint')}
          placeholder="ustoz.uz"
          autoCapitalize="none"
          spellCheck={false}
          inputMode="url"
          maxLength={300}
        />
      </FormBody>
    </>
  );
}

function Chosen({ domain }: { domain: Domain }) {
  const { run, isBusy } = useAction();
  const { name, state, problem } = domain;

  async function remove() {
    const isSure = await ask({
      title: t('domain.removeSure', { name }),
      text: t('domain.removeText'),
      action: t('domain.remove'),
      isDangerous: true,
    });
    if (isSure) await run(() => send(api.DELETE('/centre/domain')), t('domain.removed'));
  }

  return (
    <div className="form">
      <p className="domain">
        <Globe aria-hidden />
        {state === 'live' ? (
          <a href={`https://${name}/`} target="_blank" rel="noreferrer">
            {name}
          </a>
        ) : (
          <strong>{name}</strong>
        )}
        <Chip tone={TONES[state]}>{t(`domainState.${state}`)}</Chip>
      </p>
      <p>{t(`domainAbout.${state}`)}</p>
      {problem && <p className="notice">{t(`domainProblem.${problem}`)}</p>}
      {state !== 'live' && (
        <ol className="domain__records">
          {domain.records.map(({ kind, host, value }) => (
            <li key={host + value}>
              <h3>{t('domain.record', { kind })}</h3>
              <LinkLine label={t('domain.host')} link={host} />
              <LinkLine label={t('domain.value')} link={value} />
            </li>
          ))}
        </ol>
      )}
      {state !== 'live' && <p className="muted">{t('domain.recordsHint')}</p>}
      {domain.checked_at && (
        <p className="muted">
          {t('domain.checkedAt', { at: formatMoment(domain.checked_at) })}
        </p>
      )}
      <div className="form-actions">
        <Button
          icon={RotateCw}
          isBusy={isBusy}
          onClick={() => run(() => send(api.POST('/centre/domain/check')), t('domain.checked'))}
        >
          {t('domain.check')}
        </Button>
        <Button variant="quiet" icon={Unplug} disabled={isBusy} onClick={remove}>
          {t('domain.remove')}
        </Button>
      </div>
    </div>
  );
}
