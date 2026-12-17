import { ChevronDown, ChevronUp, Mic, MicOff, Phone, PhoneOff, X } from 'lucide-react';
import { useEffect, useState, type MouseEvent } from 'react';
import { Link } from 'react-router';
import { $api, type Schema } from '@/api/client';
import { useCan, useMe } from '@/api/me';
import { queryClient } from '@/api/query';
import { t } from '@/i18n';
import { formatLength, formatPhone } from '@/i18n/format';
import { Button } from '@/ui/button';
import { Balance } from '@/ui/money';
import { storedInTab } from '@/ui/storage';
import { nameOf, NoteForm, useSeat } from './parts';
import {
  answer,
  connect,
  hangUp,
  isSameNumber,
  softphone,
  toggleMute,
  type Talk,
} from './softphone';

type Live = Schema['LiveCall'];
const EVERY = 4000;
const EVERY_IN_CALL = 1500; // who it is must be seen before one answers
const LIVE = ['get', '/calls/live'];
const CLOSED = 'tizm.calls.closed'; // also after the page is loaded again

/** Who is calling, on top of every page, for those who have a telephone here. */
export function LiveCalls() {
  const { extension } = useMe();
  const can = useCan();
  return extension && can('calls.read') ? <Listening /> : null;
}

/** Is it the call that this browser has now? */
function isOurs({ state, direction, phone_number }: Live, talk: Talk | null): boolean {
  if (!talk || state === 'done' || state === 'missed') return false;
  return talk.direction === direction && isSameNumber(talk.number, phone_number);
}

function Listening() {
  const seat = useSeat().data?.web;
  const { talk } = softphone.use();
  const [login, password] = [seat?.login, seat?.password];
  useEffect(() => {
    if (login && password) return connect({ login, password });
  }, [login, password]);
  // The exchange tells the server and this browser at the same moment.
  const moment = talk?.state;
  useEffect(() => {
    void queryClient.invalidateQueries({ queryKey: LIVE });
  }, [moment]);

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
    { refetchInterval: talk ? EVERY_IN_CALL : EVERY, staleTime: 0, retry: false },
  );
  const calls = (data ?? []).filter(({ id }) => !closed.includes(id));
  const ours = calls.find((call) => isOurs(call, talk));
  return (
    <div className="live-calls" role="status" aria-live="assertive">
      {calls.map((call) => (
        <LiveCard
          key={call.id}
          call={call}
          talk={call === ours ? talk : null}
          onClose={() => close(call.id)}
        />
      ))}
      {talk && !ours && <TalkCard talk={talk} />}
    </div>
  );
}

function stateOf({ state, direction, talk_seconds }: Live): string {
  if (state === 'ringing' || state === 'talking') return t(`live.${direction}.${state}`);
  return t('live.done', { length: formatLength(talk_seconds) });
}

/** The state in the browser is newer than what the server says. */
function wordsOf({ direction, state }: Talk): string {
  return t(`live.${direction}.${state === 'talking' ? 'talking' : 'ringing'}`);
}

function TalkButtons({ talk }: { talk: Talk }) {
  const { state, direction, isMuted } = talk;
  const isAsked = direction === 'in' && state !== 'talking';
  return (
    <div className="live-call__buttons">
      {isAsked && (
        <Button
          variant="primary"
          icon={Phone}
          isBusy={state === 'answering'}
          onClick={() => void answer()}
        >
          {t('softphone.answer')}
        </Button>
      )}
      {state === 'talking' && (
        <Button icon={isMuted ? MicOff : Mic} aria-pressed={isMuted} onClick={toggleMute}>
          {t(isMuted ? 'softphone.unmute' : 'softphone.mute')}
        </Button>
      )}
      <Button variant="danger" icon={PhoneOff} onClick={hangUp}>
        {t(isAsked ? 'softphone.refuse' : 'softphone.hangUp')}
      </Button>
    </div>
  );
}

/** Until the server knows about the call, or if its card has been closed. */
function TalkCard({ talk }: { talk: Talk }) {
  const number = talk.number.replace(/^(?=998\d{9}$)/, '+');
  return (
    <section className="live-call" data-state={talk.state === 'talking' ? 'talking' : 'ringing'}>
      <header>
        <p>{wordsOf(talk)}</p>
      </header>
      <div className="live-call__body">
        <h2>{number ? formatPhone(number) : t('call.hidden')}</h2>
      </div>
      <TalkButtons talk={talk} />
    </section>
  );
}

type Card = { call: Live; talk: Talk | null; onClose: () => void };

function LiveCard({ call, talk, onClose }: Card) {
  const { students = [], lead, phone_number: number } = call;
  const state = talk?.state === 'talking' ? 'talking' : call.state;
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
          {talk ? wordsOf(talk) : stateOf(call)}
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
      {talk && <TalkButtons talk={talk} />}
    </section>
  );
}
