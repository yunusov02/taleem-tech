import { useEffect, useState } from 'react';
import { Link, Navigate, useLocation, useNavigate } from 'react-router';
import { brand, pageTitle } from '@/api/brand';
import { $api, api } from '@/api/client';
import { startSession, useSession } from '@/api/me';
import { send } from '@/api/query';
import { LANGUAGES, language, setLanguage, t, type Language } from '@/i18n';
import { Button } from '@/ui/button';
import { FormBody, PhoneField, TextField, useForm } from '@/ui/form';
import { Logo } from '@/ui/logo';
import { useAction } from '@/ui/overlays';
import { Load } from '@/ui/page';

export function LoginPage() {
  const session = useSession();
  const navigate = useNavigate();
  const from = (useLocation().state as { from?: string } | null)?.from ?? '/today';
  const ways = $api.useQuery('get', '/auth/ways', {}, { staleTime: Infinity });
  const [withPassword, setWithPassword] = useState(false);
  useEffect(() => {
    document.title = pageTitle(t('login.title'));
  }, []);

  async function enter() {
    await startSession();
    navigate(from, { replace: true });
  }

  if (session.data) return <Navigate to={from} replace />;
  return (
    <div className="login">
      <header className="login__head">
        <Home />
        <select
          className="language"
          aria-label={t('account.language')}
          value={language}
          onChange={(event) => setLanguage(event.target.value as Language)}
        >
          {Object.entries(LANGUAGES).map(([code, name]) => (
            <option key={code} value={code}>
              {name}
            </option>
          ))}
        </select>
      </header>
      <main className="login__main">
        <h1 className="display">{t('login.welcome')}</h1>
        <div className="login__sheet">
          <Load query={ways}>
            {({ telegram_bot: bot }) =>
              bot && !withPassword ? (
                <WithCode bot={bot} onEnter={enter} onPassword={() => setWithPassword(true)} />
              ) : (
                <>
                  <WithPassword onEnter={enter} />
                  {bot ? (
                    <Button variant="quiet" onClick={() => setWithPassword(false)}>
                      {t('login.useCode')}
                    </Button>
                  ) : (
                    <p className="muted">{t('login.forgot')}</p>
                  )}
                </>
              )
            }
          </Load>
        </div>
      </main>
    </div>
  );
}

/** At the own address of a centre the first page is drawn by the server: backend/apps/site. */
function Home() {
  const own = brand();
  if (!own)
    return (
      <Link to="/" aria-label={t('login.home')}>
        <Logo />
      </Link>
    );
  return own.has_site ? (
    <a href="/">
      <Logo />
    </a>
  ) : (
    <Logo />
  );
}

function WithPassword({ onEnter }: { onEnter: () => Promise<void> }) {
  const form = useForm({ login: '', password: '' }, async (body) => {
    await send(api.POST('/auth/session', { body }));
    await onEnter();
  });
  return (
    <FormBody form={form} action={t('login.action')}>
      <TextField
        form={form}
        name="login"
        label={t('login.login')}
        autoComplete="username"
        autoCapitalize="none"
        spellCheck={false}
        autoFocus
      />
      <TextField
        form={form}
        name="password"
        label={t('login.password')}
        type="password"
        autoComplete="current-password"
      />
    </FormBody>
  );
}

function askForCode(phone_number: string) {
  return send(api.POST('/auth/code', { body: { phone_number } }));
}

function WithCode({
  bot,
  onEnter,
  onPassword,
}: {
  bot: string;
  onEnter: () => Promise<void>;
  onPassword: () => void;
}) {
  const [phone, setPhone] = useState<string | null>(null);
  const form = useForm({ phone_number: '' }, async ({ phone_number }) => {
    await askForCode(phone_number);
    setPhone(phone_number);
  });
  if (phone)
    return <Code phone={phone} bot={bot} onEnter={onEnter} onBack={() => setPhone(null)} />;
  return (
    <>
      <FormBody form={form} action={t('login.getCode')}>
        <PhoneField
          form={form}
          name="phone_number"
          label={t('login.phone')}
          hint={t('login.phoneHint')}
        />
      </FormBody>
      <Button variant="quiet" onClick={onPassword}>
        {t('login.usePassword')}
      </Button>
    </>
  );
}

function Code({
  phone,
  bot,
  onEnter,
  onBack,
}: {
  phone: string;
  bot: string;
  onEnter: () => Promise<void>;
  onBack: () => void;
}) {
  const form = useForm({ code: '' }, async ({ code }) => {
    const body = { phone_number: phone, code: code.replace(/\s/g, '') };
    await send(api.POST('/auth/session/code', { body }));
    await onEnter();
  });
  const { run, isBusy } = useAction();
  return (
    <>
      <p>{t('login.sent', { phone })}</p>
      <FormBody form={form} action={t('login.action')} onCancel={onBack}>
        <TextField
          form={form}
          name="code"
          label={t('login.code')}
          inputMode="numeric"
          autoComplete="one-time-code"
          pattern="\s*(\d\s*){6}"
          title={t('login.codeTitle')}
          autoFocus
        />
      </FormBody>
      <div className="login__help">
        <p className="muted">
          {t('login.noCode')}{' '}
          <a href={`https://t.me/${bot}`} target="_blank" rel="noreferrer">
            @{bot}
          </a>
        </p>
        <Button
          isBusy={isBusy}
          onClick={() => run(() => askForCode(phone), t('login.sentAgain'))}
        >
          {t('login.again')}
        </Button>
      </div>
    </>
  );
}
