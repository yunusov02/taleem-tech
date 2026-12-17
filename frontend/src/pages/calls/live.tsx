import { ChevronDown, ChevronUp, X } from 'lucide-react';
import { useState, type MouseEvent } from 'react';
import { Link } from 'react-router';
import { $api, type Schema } from '@/api/client';
import { useCan, useMe } from '@/api/me';
import { t } from '@/i18n';
import { formatLength, formatPhone } from '@/i18n/format';
import { Balance } from '@/ui/money';
import { storedInTab } from '@/ui/storage';
import { nameOf, NoteForm } from './parts';

type Live = Schema['LiveCall'];
const EVERY = 4000;
const CLOSED = 'tizm.calls.closed'; // also after the page is loaded again

/** Who is calling, on top of every page, for those who have a telephone here. */
export function LiveCalls() {
  const { extension } = useMe();
  const can = useCan();
  return extension && can('calls.read') ? <Listening /> : null;
}

function Listening() {
  const [closed, setClosed] = useState(() => storedInTab.get(CLOSED)?.split(' ') ?? []);
  const close = (id: string) => {
    const next = [...closed, id].slice(-20);
    storedInTab.set(CLOSED, next.join(' '));
    setClosed(next);
  };
  const { data } = $api.useQuery(
    'get',
    '/calls/live',
    {},
    { refetchInterval: EVERY, staleTime: 0, retry: false },
  );
  const calls = (data ?? []).filter(({ id }) => !closed.includes(id));
  return (
    <div className="live-calls" role="status" aria-live="assertive">
      {calls.map((call) => (
        <LiveCard key={call.id} call={call} onClose={() => close(call.id)} />
      ))}
    </div>
  );
}

function stateOf({ state, direction, talk_seconds }: Live): string {
  if (state === 'ringing' || state === 'talking') return t(`live.${direction}.${state}`);
  return t('live.done', { length: formatLength(talk_seconds) });
}

function LiveCard({ call, onClose }: { call: Live; onClose: () => void }) {
  const { state, students = [], lead, phone_number: number } = call;
  const role = call.person && t(`caller.${call.person.kind}`);
  const isNamed = Boolean(call.person?.name);
  const [isFolded, setFolded] = useState(false);
  const Arrow = isFolded ? ChevronUp : ChevronDown;

  /** On a phone the card lies over the page that has just been opened. */
  function makeRoom({ target }: MouseEvent) {
    const isLink = target instanceof Element && target.closest('a');
    if (isLink && window.innerWidth < 900) setFolded(true);
  }

  return (
    <section className="live-call" data-state={state}>
      <header>
        <p>
          {stateOf(call)}
          {isFolded && <small>{nameOf(call)}</small>}
        </p>
        <button
          type="button"
          aria-expanded={!isFolded}
          aria-label={t(isFolded ? 'live.unfold' : 'live.fold')}
          onClick={() => setFolded(!isFolded)}
        >
          <Arrow aria-hidden />
        </button>
        <button type="button" aria-label={t('action.close')} onClick={onClose}>
          <X aria-hidden />
        </button>
      </header>
      <div className="live-call__body" hidden={isFolded} onClick={makeRoom}>
        <h2>{nameOf(call)}</h2>
        <p className="muted">
          {[isNamed && number && formatPhone(number), role].filter(Boolean).join(', ')}
        </p>
        {students.length > 0 && (
          <ul>
            {students.map((student) => (
              <li key={student.id}>
                <Link to={`/students/${student.id}`}>{student.name}</Link>
                <span>{student.groups.join(', ') || t('live.noGroup')}</span>
                {student.balance != null && (
                  <span>
                    {t('student.balance')}: <Balance value={student.balance} />
                  </span>
                )}
              </li>
            ))}
          </ul>
        )}
        {lead && (
          <ul>
            <li>
              <Link to={`/leads/${lead.id}`}>{t('live.openLead')}</Link>
              <span>{[lead.stage, lead.course].filter(Boolean).join(', ')}</span>
              {lead.notes && <p>{lead.notes}</p>}
            </li>
          </ul>
        )}
        {state !== 'ringing' && (
          <NoteForm call={call} onSaved={state === 'done' ? onClose : undefined} />
        )}
      </div>
    </section>
  );
}
