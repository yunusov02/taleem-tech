import { ChevronRight } from 'lucide-react';
import { useEffect, type ReactNode } from 'react';
import { Link, Navigate } from 'react-router';
import { useTelegram } from '@/api/telegram';
import { t } from '@/i18n';
import { formatPhone } from '@/i18n/format';
import { launch } from '@/telegram';
import { Load } from '@/ui/page';
import { FamilyFrame } from './frame';

/** The first page of the Mini App: finds out who has come and leads them on. */
export function TelegramPage() {
  const query = useTelegram();
  useEffect(() => {
    document.title = t('telegram.title');
  }, []);
  if (!launch)
    return (
      <Notice title={t('telegram.onlyThere')} text={t('telegram.onlyThereText')}>
        <Link to="/login">{t('login.action')}</Link>
      </Notice>
    );
  return (
    <FamilyFrame>
      <Load query={query}>
        {({ staff, family, phone_number: phone }) => {
          if (!phone)
            return <Notice title={t('telegram.noNumber')} text={t('telegram.noNumberText')} />;
          if (staff && family) return <Choice />;
          if (staff) return <Navigate to="/today" replace />;
          if (family) return <Navigate to="/family" replace />;
          return (
            <Notice
              title={t('telegram.nobody', { phone: formatPhone(phone) })}
              text={t('telegram.nobodyText')}
            >
              <button type="button" className="link" onClick={() => location.assign('/tg')}>
                {t('telegram.again')}
              </button>
            </Notice>
          );
        }}
      </Load>
    </FamilyFrame>
  );
}

function Notice({
  title,
  text,
  children,
}: {
  title: string;
  text: string;
  children?: ReactNode;
}) {
  return (
    <section className="sheet family__notice">
      <h1>{title}</h1>
      <p>{text}</p>
      {children}
    </section>
  );
}

/** A teacher whose child learns here too. */
function Choice() {
  return (
    <>
      <h1>{t('telegram.where')}</h1>
      <nav className="family__choice">
        <Link to="/today">
          <span>
            <strong>{t('telegram.work')}</strong>
            <small>{t('telegram.workText')}</small>
          </span>
          <ChevronRight aria-hidden />
        </Link>
        <Link to="/family">
          <span>
            <strong>{t('telegram.family')}</strong>
            <small>{t('telegram.familyText')}</small>
          </span>
          <ChevronRight aria-hidden />
        </Link>
      </nav>
    </>
  );
}
