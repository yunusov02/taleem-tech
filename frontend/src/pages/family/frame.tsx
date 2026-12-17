import type { ReactNode } from 'react';
import { LANGUAGES, language, setLanguage, t, type Language } from '@/i18n';
import { Logo } from '@/ui/logo';

/** Pages for students and parents: one narrow column, also on a computer. */
export function FamilyFrame({ children }: { children: ReactNode }) {
  return (
    <div className="family">
      <header className="family__head">
        <Logo />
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
      <main>{children}</main>
    </div>
  );
}
