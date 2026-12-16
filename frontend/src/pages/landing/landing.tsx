import { useEffect, useState, type ReactNode } from 'react';
import { Link } from 'react-router';
import { api } from '@/api/client';
import { send } from '@/api/query';
import { LANGUAGES, language, setLanguage, t, type Key, type Language } from '@/i18n';
import { formatPhone } from '@/i18n/format';
import { FormBody, orNull, PhoneField, TextAreaField, TextField, useForm } from '@/ui/form';
import { Logo } from '@/ui/logo';
import { Balance } from '@/ui/money';
import { Chip } from '@/ui/page';
import { Journal } from './journal';

export function LandingPage() {
  useEffect(() => {
    document.title = t('landing.title');
  }, []);
  return (
    <div className="landing">
      <div className="landing__hero">
        <header className="login__head">
          <Logo />
          <nav>
            <select
              className="language"
              aria-label={t('landing.language')}
              value={language}
              onChange={(event) => setLanguage(event.target.value as Language)}
            >
              {Object.entries(LANGUAGES).map(([code, name]) => (
                <option key={code} value={code}>
                  {name}
                </option>
              ))}
            </select>
            <Link to="/login">{t('login.action')}</Link>
          </nav>
        </header>
        <div className="landing__first">
          <div>
            <h1 className="display">{t('landing.headline')}</h1>
            <p>{t('landing.text')}</p>
            <a href="#ariza" className="landing__apply">
              {t('landing.apply')}
            </a>
          </div>
          <Journal />
        </div>
      </div>
      <main>
        <section className="landing__features">
          <h2>{t('landing.features')}</h2>
          <ul>
            {FEATURES.map(({ title, text, example }) => (
              <li key={title}>
                <div className="landing__example" aria-hidden>
                  {example}
                </div>
                <h3>{t(title)}</h3>
                <p>{t(text)}</p>
              </li>
            ))}
          </ul>
        </section>
        <section className="landing__form" id="ariza">
          <div>
            <h2 className="display">{t('landing.formTitle')}</h2>
            <p>{t('landing.formText')}</p>
          </div>
          <div className="login__sheet">
            <Application />
          </div>
        </section>
      </main>
      <footer className="landing__footer">
        <a href="https://qtest.uz">{t('landing.footer')}</a>
        <Link to="/login">{t('login.action')}</Link>
      </footer>
    </div>
  );
}

// Every example is drawn as it looks in the product itself.
const FEATURES: { title: Key; text: Key; example: ReactNode }[] = [
  {
    title: 'landing.students',
    text: 'landing.studentsText',
    example: (
      <>
        <span>
          <strong>Malika Karimova</strong>
          <Chip tone="good">{t('studentStatus.active')}</Chip>
        </span>
        <small>
          {t('landing.course')}, {t('landing.course2')}
        </small>
      </>
    ),
  },
  {
    title: 'landing.payments',
    text: 'landing.paymentsText',
    example: (
      <>
        <span>
          <strong>Jasur</strong>
          <Balance value="-250000" />
        </span>
        <span>
          <strong>Dilnoza</strong>
          <Balance value="0" />
        </span>
      </>
    ),
  },
  {
    title: 'landing.groups',
    text: 'landing.groupsText',
    example: (
      <span>
        <span className="lesson-block" data-state="held">
          <span className="number">09:00–10:30</span>
          <strong>{t('landing.course')}</strong>
        </span>
        <span className="lesson-block">
          <span className="number">14:00–15:30</span>
          <strong>{t('landing.course2')}</strong>
        </span>
      </span>
    ),
  },
  {
    title: 'landing.leads',
    text: 'landing.leadsText',
    example: (
      <>
        <strong>Sardor</strong>
        <small>{t('landing.trial')}</small>
      </>
    ),
  },
  {
    title: 'landing.staff',
    text: 'landing.staffText',
    example: (
      <span className="chips">
        {(['landing.role1', 'landing.role2', 'landing.role3', 'landing.role4'] as const).map(
          (role) => (
            <Chip key={role}>{t(role)}</Chip>
          ),
        )}
      </span>
    ),
  },
  {
    title: 'landing.phone',
    text: 'landing.phoneText',
    example: (
      <span className="landing__words">
        <strong>Davomat</strong>
        <strong>Давомат</strong>
        <strong>Посещение</strong>
      </span>
    ),
  },
];

function Application() {
  const [phone, setPhone] = useState<string | null>(null);
  const form = useForm(
    { name: '', phone_number: '', centre_name: '', comment: '', website: '' },
    async ({ comment, ...values }) => {
      await send(api.POST('/applications', { body: { ...values, comment: orNull(comment) } }));
      setPhone(values.phone_number);
    },
  );
  if (phone)
    return (
      <div role="status">
        <h3>{t('landing.sent')}</h3>
        <p>{t('landing.sentText', { phone: formatPhone(phone) })}</p>
      </div>
    );
  return (
    <FormBody form={form} action={t('landing.apply')}>
      <TextField
        form={form}
        name="name"
        label={t('landing.name')}
        minLength={2}
        maxLength={100}
        autoComplete="name"
      />
      <PhoneField form={form} name="phone_number" label={t('common.phone')} />
      <TextField
        form={form}
        name="centre_name"
        label={t('landing.centre')}
        minLength={2}
        maxLength={100}
        autoComplete="organization"
      />
      <TextAreaField
        form={form}
        name="comment"
        label={t('landing.comment')}
        rows={2}
        isOptional
      />
      {/* Only robots fill this in. */}
      <input
        className="visually-hidden"
        name="website"
        tabIndex={-1}
        autoComplete="off"
        aria-hidden
        value={form.values.website}
        onChange={({ target }) => form.set({ website: target.value })}
      />
    </FormBody>
  );
}
