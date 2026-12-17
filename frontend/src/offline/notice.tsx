import { CloudOff } from 'lucide-react';
import { useEffect } from 'react';
import { Link } from 'react-router';
import { api } from '@/api/client';
import { useMe } from '@/api/me';
import { queryClient } from '@/api/query';
import { t } from '@/i18n';
import { formatTime } from '@/i18n/format';
import { toast } from '@/ui/overlays';
import { connection } from './memory';
import { deliver, useWaiting } from './outbox';

const TRY_AGAIN = 30_000;

async function tryAgain() {
  const sent = await deliver();
  if (sent) toast(t('offline.sent', { count: sent }));
}

/** Above every page, but only if there is no connection or something waits for it. */
export function ConnectionNotice() {
  const { membership_id } = useMe();
  const { isLost, since } = connection.use();
  const waiting = useWaiting(membership_id);
  const refused = waiting.filter(({ problem }) => problem);
  const isWaiting = waiting.length > refused.length;

  useEffect(() => {
    if (!isLost && !isWaiting) return;
    const check = () => void (isWaiting ? tryAgain() : api.GET('/health').catch(() => null));
    if (!isLost) check();
    const timer = setInterval(check, TRY_AGAIN);
    addEventListener('online', check);
    return () => {
      clearInterval(timer);
      removeEventListener('online', check);
    };
  }, [isLost, isWaiting]);

  useEffect(() => {
    if (!isLost) return;
    // Runs when the connection is back: what is on the screen may be old.
    return () => void queryClient.invalidateQueries();
  }, [isLost]);

  if (!isLost && !waiting.length) return null;
  return (
    <div className="connection" role="status">
      <CloudOff aria-hidden />
      <div>
        {isLost && (
          <p>
            <strong>{t('offline.lost')}</strong>{' '}
            {since && t('offline.since', { time: formatTime(new Date(since).toISOString()) })}
          </p>
        )}
        {waiting.length > 0 && (
          <p>
            {t(refused.length ? 'offline.refused' : 'offline.waiting')}{' '}
            {(refused.length ? refused : waiting).map(({ lesson, group, startsAt }, index) => (
              <span key={lesson}>
                {index > 0 && ', '}
                <Link to={`/lessons/${lesson}`}>
                  {group} ({formatTime(startsAt)})
                </Link>
              </span>
            ))}
          </p>
        )}
      </div>
    </div>
  );
}
