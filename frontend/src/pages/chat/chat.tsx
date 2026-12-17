import { BellOff, MessageSquarePlus } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router';
import { $api, type Schema } from '@/api/client';
import { t } from '@/i18n';
import { formatDayMonth, formatTime, localDay, today } from '@/i18n/format';
import { Button } from '@/ui/button';
import { Empty, Load, Page, useFilters } from '@/ui/page';
import { Initials, NewChat } from './people';
import { Talk } from './talk';

const EVERY = 8000;

/** The list, and next to it what is open. On a phone one of them at a time. */
export function ChatPage() {
  const openId = useFilters().get('with') || null;
  const [isNew, setNew] = useState(false);
  const query = $api.useQuery('get', '/chats', {}, { refetchInterval: EVERY, staleTime: 0 });
  return (
    <div className="messenger-page" data-open={openId !== null || undefined}>
      <Page
        title={t('menu.chat')}
        actions={
          <Button variant="primary" icon={MessageSquarePlus} onClick={() => setNew(true)}>
            {t('chat.new')}
          </Button>
        }
      >
        <div className="messenger">
          <nav className="messenger__list" aria-label={t('chat.list')}>
            <Load query={query}>
              {(rows) =>
                rows.length ? (
                  <ul>
                    {rows.map((row) => (
                      <Row key={row.id} row={row} isOpen={row.id === openId} />
                    ))}
                  </ul>
                ) : (
                  <Empty text={t('chat.empty')} />
                )
              }
            </Load>
          </nav>
          {openId ? (
            <Talk key={openId} id={openId} />
          ) : (
            <section className="talk talk--none">
              <p>{t('chat.choose')}</p>
              <p className="muted">{t('chat.private')}</p>
            </section>
          )}
        </div>
      </Page>
      {isNew && <NewChat onClose={() => setNew(false)} />}
    </div>
  );
}

function lastLine({ last, is_group }: Schema['ChatRow']): string {
  if (!last) return t('chat.nothing');
  const text = last.is_erased ? t('chat.erased') : last.text || t('chat.picture');
  if (last.is_own) return t('chat.by', { name: t('chat.me'), text });
  return is_group ? t('chat.by', { name: last.author.split(' ')[0] ?? '', text }) : text;
}

function Row({ row, isOpen }: { row: Schema['ChatRow']; isOpen: boolean }) {
  const isToday = localDay(row.last_at) === today();
  return (
    <li>
      <Link
        to={`/chat?with=${row.id}`}
        aria-current={isOpen || undefined}
        data-unread={row.unread > 0 || undefined}
      >
        <Initials name={row.name} isGroup={row.is_group} />
        <span className="messenger__text">
          <strong>
            {row.name}
            {row.is_muted && <BellOff aria-label={t('chat.muted')} />}
          </strong>
          <small>{lastLine(row)}</small>
        </span>
        <span className="messenger__side">
          <time dateTime={row.last_at}>
            {isToday ? formatTime(row.last_at) : formatDayMonth(row.last_at)}
          </time>
          {row.unread > 0 && (
            <span className="badge" data-muted={row.is_muted || undefined}>
              <span className="visually-hidden">{t('chat.unread')} </span>
              {row.unread}
            </span>
          )}
        </span>
      </Link>
    </li>
  );
}
