import { Camera as CameraIcon, CameraOff } from 'lucide-react';
import { useEffect, useState, type FormEvent } from 'react';
import { useParams } from 'react-router';
import { pageTitle } from '@/api/brand';
import { $api, api, type Schema } from '@/api/client';
import { hasCode, problem } from '@/api/problem';
import { t } from '@/i18n';
import { formatDay, formatTime, today } from '@/i18n/format';
import { Button } from '@/ui/button';
import { Loading } from '@/ui/page';
import { QrCode } from '@/ui/qr';
import { Camera } from './camera';

type Said = { title: string; text?: string; isError?: boolean };
const SAID_FOR = 4500;

/** A tablet at the entrance. It stands there all day, and nobody has signed in on it. */
export function DoorPage() {
  const { key = '' } = useParams();
  const query = $api.useQuery(
    'get',
    '/doors/{key}',
    { params: { path: { key } } },
    {
      // Before the code becomes old.
      refetchInterval: ({ state }) => (state.data?.seconds ?? 20) * 750,
      refetchIntervalInBackground: true,
      staleTime: 0,
    },
  );
  useAwake();
  if (hasCode(query.error, 'link_closed'))
    return <main className="door door--closed">{t('door.closed')}</main>;
  if (!query.data) return <Loading />;
  return <Screen door={query.data} doorKey={key} isOffline={query.isError} />;
}

/** The tablet must not fall asleep. Where the browser cannot help, its settings can. */
function useAwake() {
  useEffect(() => {
    let lock: WakeLockSentinel | undefined;
    async function hold() {
      if (document.visibilityState !== 'visible') return;
      lock = await navigator.wakeLock?.request('screen').catch(() => undefined);
    }
    void hold();
    document.addEventListener('visibilitychange', hold);
    return () => {
      document.removeEventListener('visibilitychange', hold);
      void lock?.release();
    };
  }, []);
}

function useNow(): Date {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(timer);
  }, []);
  return now;
}

function Screen({
  door,
  doorKey,
  isOffline,
}: {
  door: Schema['DoorRead'];
  doorKey: string;
  isOffline: boolean;
}) {
  const now = useNow();
  const [said, setSaid] = useState<Said | null>(null);
  useEffect(() => {
    document.title = pageTitle(door.centre);
  }, [door.centre]);
  useEffect(() => {
    if (!said) return;
    const timer = setTimeout(() => setSaid(null), SAID_FOR);
    return () => clearTimeout(timer);
  }, [said]);

  async function read(code: string) {
    const { data, error } = await api
      .POST('/doors/{key}/arrivals', { params: { path: { key: doorKey } }, body: { code } })
      .catch((reason: unknown) => ({ data: undefined, error: reason }));
    if (!data) return setSaid({ title: problem(error), isError: true });
    setSaid({
      title: t('door.welcome', { name: data.name }),
      text: data.starts_at
        ? t('door.lesson', { group: data.group ?? '', time: formatTime(data.starts_at) })
        : t('door.noLesson'),
    });
  }

  return (
    <main className="door">
      <header className="door__head">
        <div className="door__centre">
          {door.logo_url && <img src={door.logo_url} alt="" />}
          <div>
            <h1>{door.centre}</h1>
            <p>{door.branch}</p>
          </div>
        </div>
        <div className="door__clock">
          <time>{formatTime(now.toISOString())}</time>
          <p>{formatDay(today())}</p>
        </div>
      </header>
      <div className="door__ways">
        {door.code && (
          <section className="door__scan">
            <div className="door__code">
              {isOffline ? <p>{t('door.offline')}</p> : <QrCode text={door.code} label={t('door.qr')} />}
            </div>
            <div>
              <h2>{t('door.scan')}</h2>
              <p>{t('door.scanText')}</p>
            </div>
          </section>
        )}
        <Card onRead={read} />
      </div>
      <div className="door__said" role="status" aria-live="assertive">
        {said && (
          <div className={said.isError ? 'door__answer door__answer--bad' : 'door__answer'}>
            <strong>{said.title}</strong>
            {said.text && <p>{said.text}</p>}
          </div>
        )}
      </div>
    </main>
  );
}

/** For those who have no phone: a printed card, or its number. */
function Card({ onRead }: { onRead: (code: string) => Promise<void> }) {
  const [code, setCode] = useState('');
  const [isOn, setOn] = useState(false);
  const [hasFailed, setFailed] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    const typed = code.trim();
    setCode('');
    if (typed) await onRead(typed);
  }

  return (
    <section className="door__card">
      <h2>{t('door.card')}</h2>
      <p>{t('door.cardText')}</p>
      {/* A card reader that is plugged in types the code and presses Enter. */}
      <form onSubmit={submit}>
        <input
          value={code}
          onChange={(event) => setCode(event.target.value)}
          aria-label={t('student.code')}
          placeholder="ABC123456"
          autoComplete="off"
          autoCapitalize="characters"
          autoFocus
        />
        <Button type="submit" variant="primary">
          {t('door.enter')}
        </Button>
      </form>
      {isOn && (
        <Camera
          onRead={(text) => void onRead(text)}
          onFail={() => {
            setOn(false);
            setFailed(true);
          }}
        />
      )}
      {hasFailed && <p className="door__failed">{t('door.noCamera')}</p>}
      <div>
        <Button icon={isOn ? CameraOff : CameraIcon} onClick={() => (setFailed(false), setOn(!isOn))}>
          {isOn ? t('door.cameraOff') : t('door.cameraOn')}
        </Button>
      </div>
    </section>
  );
}
