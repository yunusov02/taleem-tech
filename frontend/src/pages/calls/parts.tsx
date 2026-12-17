import { Phone, PhoneIncoming, PhoneMissed, PhoneOutgoing } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router';
import { $api, api, type Schema } from '@/api/client';
import { useCan, useMe } from '@/api/me';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { formatLength, formatMoment, formatPhone } from '@/i18n/format';
import { Button, LinkButton } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import { FormBody, orNull, TextAreaField, useForm } from '@/ui/form';
import { toast, useAction } from '@/ui/overlays';
import { Empty, Facts, Load, Sheet } from '@/ui/page';
import { call, softphone } from './softphone';

export type Call = Schema['CallRead'];

// --- calling --------------------------------------------------------------

/** How this person is connected to our own exchange. Empty: there is none, or no number. */
export function useSeat() {
  const { extension } = useMe();
  const isAsked = useCan()('calls.read') && Boolean(extension);
  const options = { enabled: isAsked, staleTime: 5 * 60_000 };
  return $api.useQuery('get', '/calls/seat', {}, options);
}

/** Whoever has a telephone in the centre calls with it, the others with their own. */
export function useDial() {
  const { extension } = useMe();
  const can = useCan();
  const { run, isBusy } = useAction();
  const seat = useSeat();
  const { talk } = softphone.use();
  if (!extension || !can('calls.read')) return null;
  const isOwn = Boolean(seat.data);
  return {
    isBusy: isBusy || seat.isPending || (isOwn && talk !== null),
    dial: (phone_number: string) => {
      if (isOwn) return run(() => call(phone_number));
      return run(() => send(api.POST('/calls', { body: { phone_number } })), t('call.dialled'));
    },
  };
}

export function PhoneLink({ number, hasIcon }: { number: string; hasIcon?: boolean }) {
  const dialling = useDial();
  const content = (
    <>
      {hasIcon && <Phone aria-hidden />}
      {formatPhone(number)}
    </>
  );
  if (!dialling)
    return (
      <a href={`tel:${number}`} className="number">
        {content}
      </a>
    );
  return (
    <button
      type="button"
      className="phone-link number"
      title={t('call.dial')}
      disabled={dialling.isBusy}
      onClick={() => void dialling.dial(number)}
    >
      {content}
    </button>
  );
}

// --- one call in words ----------------------------------------------------

export function nameOf({ person, phone_number }: Call): string {
  if (person?.name) return person.name;
  return phone_number ? formatPhone(phone_number) : t('call.hidden');
}

/** Who it is, next to the name. */
export function roleOf({ person }: Call): string | null {
  if (!person) return null;
  if (person.kind !== 'guardian') return t(`caller.${person.kind}`);
  return t('caller.parentOf', {
    names: (person.students ?? []).map(({ name }) => name).join(', '),
  });
}

export function pageOf({ person }: Call): string | null {
  const [student] = person?.students ?? [];
  if (student) return `/students/${student.id}`;
  return person?.lead_id ? `/leads/${person.lead_id}` : null;
}

export function resultOf(call: Call): string {
  if (call.state === 'done') return formatLength(call.talk_seconds);
  if (call.state !== 'missed') return t(`callState.${call.state}`);
  return t(call.direction === 'in' ? 'call.missedIn' : 'call.missedOut');
}

export function CallIcon({ call }: { call: Call }) {
  const Answered = call.direction === 'in' ? PhoneIncoming : PhoneOutgoing;
  const Icon = call.direction === 'in' && call.state === 'missed' ? PhoneMissed : Answered;
  return (
    <span className="call-icon" data-missed={call.needs_call_back || undefined}>
      <Icon aria-hidden />
      <span className="visually-hidden">{t(`callDirection.${call.direction}`)}</span>
    </span>
  );
}

// --- the card of a call ---------------------------------------------------

export function NoteForm({ call, onSaved }: { call: Call; onSaved?: () => void }) {
  const form = useForm({ note: call.note ?? '' }, async ({ note }) => {
    const params = { path: { call_id: call.id } };
    await send(api.PATCH('/calls/{call_id}', { params, body: { note: orNull(note) } }));
    toast(t('common.saved'));
    onSaved?.();
  });
  return (
    <FormBody form={form} action={t('action.save')}>
      <TextAreaField
        form={form}
        name="note"
        label={t('call.note')}
        maxLength={1000}
        isOptional
      />
    </FormBody>
  );
}

function Recording({ call }: { call: Call }) {
  const [hasFailed, setFailed] = useState(false);
  if (hasFailed) return <p className="muted">{t('call.noRecording')}</p>;
  return (
    <audio
      controls
      preload="none"
      className="recording"
      aria-label={t('call.recording')}
      src={`/api/v1/calls/${call.id}/recording`}
      onError={() => setFailed(true)}
    />
  );
}

export function CallDialog({ call, onClose }: { call: Call; onClose: () => void }) {
  const can = useCan();
  const dialling = useDial();
  const { run, isBusy } = useAction();
  const page = pageOf(call);
  const number = call.phone_number;

  async function settle() {
    const params = { path: { call_id: call.id } };
    const body = { needs_call_back: false };
    const isDone = await run(() => send(api.PATCH('/calls/{call_id}', { params, body })));
    if (isDone) onClose();
  }

  return (
    <Dialog title={nameOf(call)} onClose={onClose}>
      <Facts
        rows={[
          [t('call.who'), roleOf(call)],
          // With a telephone here there is a button for it.
          [
            t('common.phone'),
            number && (dialling ? formatPhone(number) : <PhoneLink number={number} />),
          ],
          [t('call.when'), formatMoment(call.started_at)],
          [t(`callDirection.${call.direction}`), resultOf(call)],
          [t('call.member'), call.member?.name],
        ]}
      />
      {call.is_recorded && can('calls.listen') && <Recording call={call} />}
      <div className="form-actions">
        {number && dialling && (
          <Button
            variant="primary"
            icon={Phone}
            isBusy={dialling.isBusy}
            onClick={() => void dialling.dial(number).then((isDone) => isDone && onClose())}
          >
            {t('call.dial')}
          </Button>
        )}
        {page && <LinkButton to={page}>{t('call.openPage')}</LinkButton>}
        {call.needs_call_back && (
          <Button isBusy={isBusy} onClick={() => void settle()}>
            {t('call.settle')}
          </Button>
        )}
      </div>
      <NoteForm call={call} />
    </Dialog>
  );
}

// --- on the page of a student or a lead -----------------------------------

const SHOWN = 5;

export function CallHistory(query: { student_id: string } | { lead_id: string }) {
  const { centre } = useMe();
  if (!useCan()('calls.read') || !centre.has_phone_line) return null;
  return <History query={query} />;
}

function History({ query }: { query: { student_id?: string; lead_id?: string } }) {
  const [opened, setOpened] = useState<Call | null>(null);
  const [limit, setLimit] = useState(SHOWN);
  const calls = $api.useQuery('get', '/calls', { params: { query: { ...query, limit } } });
  return (
    <Sheet title={t('menu.calls')} isFlush>
      <Load query={calls}>
        {({ items, total }) =>
          items.length ? (
            <>
              <ul className="calls">
                {items.map((call) => (
                  <li key={call.id}>
                    <button type="button" onClick={() => setOpened(call)}>
                      <CallIcon call={call} />
                      <span>
                        <strong>{formatMoment(call.started_at)}</strong>
                        <small>
                          {[resultOf(call), call.member?.name].filter(Boolean).join(', ')}
                        </small>
                        {call.note && <span>{call.note}</span>}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
              {total > limit && (
                <Button variant="plain" size="small" onClick={() => setLimit(100)}>
                  {t('call.showAll', { count: total })}
                </Button>
              )}
            </>
          ) : (
            <Empty text={t('call.noneYet')} />
          )
        }
      </Load>
      {opened && <CallDialog call={opened} onClose={() => setOpened(null)} />}
    </Sheet>
  );
}

/** To the settings, for those who may connect it. */
export function NotConnected() {
  const can = useCan();
  return (
    <Empty text={t('call.notConnected')}>
      {can('settings.manage') && (
        <Link to="/settings?tab=telephone" className="button">
          {t('call.connect')}
        </Link>
      )}
    </Empty>
  );
}
