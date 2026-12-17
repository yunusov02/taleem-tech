import type { RTCSession, UA } from 'jssip';
import type { Schema } from '@/api/client';
import { queryClient } from '@/api/query';
import { t } from '@/i18n';
import { toast } from '@/ui/overlays';
import { createStore } from '@/ui/store';
import { ring, type Ringing } from './ring';

// The telephone in the browser, for centres with a number at our own exchange
// (infra/asterisk). The sound goes straight to the exchange, and nothing is recorded.

export type Talk = {
  number: string; // without a plus
  direction: 'in' | 'out';
  state: 'ringing' | 'answering' | 'talking';
  isMuted: boolean;
};

export const softphone = createStore<{ isReady: boolean; talk: Talk | null }>({
  isReady: false,
  talk: null,
});

export const SEAT = ['get', '/calls/seat'];
const HOST = 'tizm';
const TRY_AGAIN = 30_000;

let agent: UA | null = null;
let current: RTCSession | null = null;
let microphone: MediaStream | null = null;
let ringing: Ringing | null = null;

/** The last nine digits: the rest is written in different ways. */
export function isSameNumber(one: string, other: string | null | undefined): boolean {
  const tail = (number: string) => number.replace(/\D/g, '').slice(-9);
  return Boolean(tail(one)) && tail(one) === tail(other ?? '');
}

/** Connects this tab. Returns how to disconnect it. */
export function connect({ login, password }: Schema['SeatPlace']): () => void {
  let isOver = false;
  let mine: UA | null = null;
  let again: ReturnType<typeof setTimeout> | undefined;

  async function start() {
    // Only those who answer here need it.
    const { UA: Agent, WebSocketInterface } = await import('jssip');
    if (isOver) return;
    const scheme = location.protocol === 'https:' ? 'wss' : 'ws';
    mine = agent = new Agent({
      sockets: [new WebSocketInterface(`${scheme}://${location.host}/phone-ws`)],
      uri: `sip:${login}@${HOST}`,
      password,
      register_expires: 120,
      session_timers: false,
      connection_recovery_max_interval: 20,
    });
    const setReady = (isReady: boolean) => softphone.set({ ...softphone.get(), isReady });
    mine.on('registered', () => setReady(true));
    mine.on('unregistered', () => setReady(false));
    mine.on('disconnected', () => setReady(false));
    mine.on('registrationFailed', () => {
      setReady(false);
      clearTimeout(again);
      // The number may have been given to somebody else, then there is another password.
      again = setTimeout(() => {
        void queryClient.invalidateQueries({ queryKey: SEAT });
        mine?.register();
      }, TRY_AGAIN);
    });
    mine.on('newRTCSession', ({ session, originator }) => {
      if (originator === 'remote') take(session);
    });
    mine.start();
  }

  function stop() {
    isOver = true;
    clearTimeout(again);
    removeEventListener('pagehide', stop);
    mine?.stop();
    if (agent === mine) agent = null;
    softphone.set({ ...softphone.get(), isReady: false });
  }

  addEventListener('pagehide', stop);
  void start();
  return stop;
}

// --- one call -------------------------------------------------------------

function change(changes: Partial<Talk>) {
  const { isReady, talk } = softphone.get();
  if (talk) softphone.set({ isReady, talk: { ...talk, ...changes } });
}

const isLeaving = (event: BeforeUnloadEvent) => event.preventDefault();

function begin(session: RTCSession, number: string, direction: Talk['direction']) {
  current = session;
  const talk: Talk = { number, direction, state: 'ringing', isMuted: false };
  softphone.set({ ...softphone.get(), talk });
  addEventListener('beforeunload', isLeaving);

  const sound = new Audio();
  sound.autoplay = true;
  const listen = (connection: RTCPeerConnection) =>
    connection.addEventListener('track', ({ track, streams }) => {
      sound.srcObject = streams[0] ?? new MediaStream([track]);
    });
  // An incoming call gets its connection when it is answered, an outgoing one has it.
  if (session.connection) listen(session.connection);
  else session.on('peerconnection', ({ peerconnection }) => listen(peerconnection));

  // There is nothing to wait for after the first addresses: the exchange is one.
  let isWaiting = false;
  session.on('icecandidate', ({ ready }) => {
    if (!isWaiting) setTimeout(ready, 700);
    isWaiting = true;
  });

  const isOver = () => {
    if (current !== session) return;
    end();
    sound.srcObject = null;
  };
  session.on('accepted', () => {
    ringing?.stop();
    change({ state: 'talking' });
  });
  session.on('ended', isOver);
  session.on('failed', ({ originator }) => {
    // What we have ended ourselves needs no explanation.
    if (direction === 'out' && originator !== 'local') toast(t('softphone.noAnswer'), true);
    isOver();
  });
}

function end() {
  ringing?.stop();
  close(microphone);
  current = microphone = ringing = null;
  removeEventListener('beforeunload', isLeaving);
  softphone.set({ ...softphone.get(), talk: null });
}

function take(session: RTCSession) {
  if (current) {
    session.terminate({ status_code: 486 }); // the telephones of the others still ring
    return;
  }
  const number = session.remote_identity?.uri.user ?? '';
  begin(session, number, 'in');
  ringing = ring('in');
}

/** Asked before the call is answered: if it is not allowed, somebody else can answer. */
async function openMicrophone(): Promise<MediaStream | null> {
  try {
    return await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true },
    });
  } catch {
    toast(t('softphone.noMicrophone'), true); // or there is none, or no https
    return null;
  }
}

const close = (stream: MediaStream | null) =>
  stream?.getTracks().forEach((track) => track.stop());

export async function answer(): Promise<void> {
  const session = current;
  if (!session || softphone.get().talk?.state !== 'ringing') return;
  change({ state: 'answering' });
  const stream = await openMicrophone();
  if (current !== session || !session.isInProgress()) {
    close(stream); // they have hung up while we were asked about the microphone
    return;
  }
  if (!stream) {
    change({ state: 'ringing' });
    return;
  }
  microphone = stream;
  session.answer({ mediaStream: stream, pcConfig: { iceServers: [] } });
}

export async function call(number: string): Promise<void> {
  if (current) return;
  if (!agent || !softphone.get().isReady) {
    toast(t('softphone.notReady'), true);
    return;
  }
  const stream = await openMicrophone();
  if (!stream || !agent || current) {
    close(stream);
    return;
  }
  microphone = stream;
  const digits = number.replace(/\D/g, '');
  const session = agent.call(`sip:${digits}@${HOST}`, {
    mediaStream: stream,
    pcConfig: { iceServers: [] },
  });
  begin(session, digits, 'out');
  ringing = ring('out');
  session.on('progress', (event) => {
    // The operator sends its own sound: a tone, or that the telephone is switched off.
    if (event.originator === 'remote' && event.response?.body) ringing?.stop();
  });
}

/** Before it is answered: no, thank you. After that: the end. */
export function hangUp(): void {
  if (!current) return;
  const isRefused = softphone.get().talk?.direction === 'in' && current.isInProgress();
  current.terminate(isRefused ? { status_code: 486 } : undefined);
}

export function toggleMute(): void {
  if (!current) return;
  const isMuted = !softphone.get().talk?.isMuted;
  if (isMuted) current.mute({ audio: true });
  else current.unmute({ audio: true });
  change({ isMuted });
}
