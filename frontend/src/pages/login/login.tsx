import { useEffect } from 'react';
import { Link, Navigate, useLocation, useNavigate } from 'react-router';
import { api } from '@/api/client';
import { startSession, useSession } from '@/api/me';
import { send } from '@/api/query';
import { LANGUAGES, language, setLanguage, t, type Language } from '@/i18n';
import { FormBody, TextField, useForm } from '@/ui/form';
import { Logo } from '@/ui/logo';

export function LoginPage() {
  const session = useSession();
  const navigate = useNavigate();
  const from = (useLocation().state as { from?: string } | null)?.from ?? '/today';
  const form = useForm({ login: '', password: '' }, async (body) => {
    await send(api.POST('/auth/session', { body }));
    await startSession();
    navigate(from, { replace: true });
  });
  useEffect(() => {
    document.title = `${t('login.title')} — Tizm`;
  }, []);

  if (session.data) return <Navigate to={from} replace />;
  return (
    <div className="login">
      <header className="login__head">
        <Link to="/" aria-label={t('login.home')}>
          <Logo />
        </Link>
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
          <p className="muted">{t('login.forgot')}</p>
        </div>
      </main>
    </div>
  );
}
