import { History, Plus, SendHorizontal, Trash2 } from 'lucide-react';
import { useEffect, useRef, useState, type FormEvent } from 'react';
import { $api, api, type Schema } from '@/api/client';
import { useCan, type Needs } from '@/api/me';
import { hasCode, problem } from '@/api/problem';
import { queryClient, send } from '@/api/query';
import { t, type Key } from '@/i18n';
import { formatMoment } from '@/i18n/format';
import { Button, IconButton } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import { ask, useAction } from '@/ui/overlays';
import { Failure, Loading, useFilters } from '@/ui/page';
import { Answer } from './answer';
import { askAssistant } from './stream';
import { toolNames } from './tools';

type Turn = Pick<Schema['TurnRead'], 'question' | 'answer' | 'error' | 'is_coming' | 'tools'>;
/** The answer that is being written. `chatId` is empty until the server has given one. */
type Live = Turn & { chatId: string | null };

/** To begin with. Nobody is offered what they may not see. */
const FIRST_QUESTIONS: [Key, Needs][] = [
  ['assistant.try.profit', 'finance.read'],
  ['assistant.try.debtors', 'payments.read'],
  ['assistant.try.risk', 'students.manage'],
  ['assistant.try.adverts', 'leads.read'],
  ['assistant.try.groups', 'groups.read'],
  ['assistant.try.today', 'assistant.use'],
];

const PATHS = ['/assistant', '/assistant/chats', '/assistant/chats/{chat_id}'];
const refresh = () =>
  queryClient.invalidateQueries({
    predicate: ({ queryKey }) => PATHS.includes(String(queryKey[1])),
  });

export function Chat({ state }: { state: Schema['AssistantState'] }) {
  const filters = useFilters();
  const chatId = filters.get('chat') || null;
  const [live, setLive] = useState<Live | null>(null);
  const [refused, setRefused] = useState<{ question: string; error: unknown } | null>(null);
  const query = $api.useQuery(
    'get',
    '/assistant/chats/{chat_id}',
    { params: { path: { chat_id: chatId ?? '' } } },
    {
      enabled: chatId !== null,
      // The page was opened anew while the answer was being written.
      refetchInterval: ({ state: { data } }) =>
        !live && data?.turns.some((turn) => turn.is_coming) ? 2000 : false,
    },
  );
  const isHere = live !== null && live.chatId === chatId;
  const turns: Turn[] = chatId ? (query.data?.turns ?? []) : [];
  // Until the answer is complete, the server's half of it is not shown.
  const shown = isHere ? [...turns.filter((turn) => !turn.is_coming), live] : turns;

  async function submit(question: string) {
    let now: Live = { question, answer: '', error: null, is_coming: true, tools: [], chatId };
    const show = (changes: Partial<Live>) => setLive((now = { ...now, ...changes }));
    show({});
    setRefused(null);
    try {
      await askAssistant(question, chatId, (event) => {
        if (event.type === 'chat') {
          show({ chatId: event.id });
          filters.set({ chat: event.id });
        } else if (event.type === 'tool') show({ tools: [...now.tools, event.name] });
        else if (event.type === 'text') show({ answer: now.answer + event.text });
        else show({ error: event.code, is_coming: false });
      });
    } catch (error) {
      // Not begun: the question goes back to where it was typed. Begun: the server
      // writes the answer to the end all the same.
      if (!now.chatId || now.chatId === chatId) setRefused({ question, error });
      if (hasCode(error, 'unauthorized')) await queryClient.invalidateQueries();
    }
    await refresh();
    setLive(null);
  }

  if (chatId && !isHere && query.error)
    return <Failure error={query.error} onRetry={() => filters.set({ chat: null })} />;
  return (
    <div className="chat">
      <Chats current={chatId} onOpen={(id) => filters.set({ chat: id })} />
      <section className="chat__talk" aria-label={t('assistant.chat')}>
        {chatId && !isHere && query.isPending ? (
          <Loading />
        ) : shown.length ? (
          <Talk turns={shown} onRetry={live ? undefined : submit} />
        ) : (
          <Beginning onChoose={submit} isBusy={live !== null} />
        )}
        {refused && (
          <p className="form-error" role="alert">
            {problem(refused.error)}
          </p>
        )}
        <Composer
          key={refused?.question}
          initial={refused?.question}
          isBusy={live !== null}
          onSend={submit}
        />
        <p className="chat__note">
          {t('assistant.mayBeWrong')}{' '}
          {t('assistant.asked', { asked: state.asked, limit: state.limit })}
        </p>
      </section>
    </div>
  );
}

function Beginning({
  onChoose,
  isBusy,
}: {
  onChoose: (text: string) => void;
  isBusy: boolean;
}) {
  const can = useCan();
  return (
    <div className="chat__begin">
      <h2>{t('assistant.begin')}</h2>
      <p className="muted">{t('assistant.beginText')}</p>
      <ul>
        {FIRST_QUESTIONS.filter(([, needs]) => can(needs))
          .slice(0, 4)
          .map(([text]) => (
            <li key={text}>
              <button type="button" disabled={isBusy} onClick={() => onChoose(t(text))}>
                {t(text)}
              </button>
            </li>
          ))}
      </ul>
    </div>
  );
}

function Talk({ turns, onRetry }: { turns: Turn[]; onRetry?: (question: string) => void }) {
  const end = useRef<HTMLDivElement>(null);
  const last = turns.at(-1);
  useEffect(() => {
    end.current?.scrollIntoView({ block: 'nearest' });
  }, [turns.length, last?.answer, last?.tools.length]);
  return (
    <div className="chat__turns">
      {turns.map((turn, index) => (
        <TurnView
          key={index}
          turn={turn}
          onRetry={turn === last && onRetry ? () => onRetry(turn.question) : undefined}
        />
      ))}
      <div ref={end} />
    </div>
  );
}

function TurnView({ turn, onRetry }: { turn: Turn; onRetry?: () => void }) {
  const names = toolNames(turn.tools);
  const last = turn.tools.at(-1);
  const isFailed = !turn.is_coming && !turn.answer;
  return (
    <article className="turn">
      <p className="turn__question">{turn.question}</p>
      {turn.answer && !turn.error && <Answer text={turn.answer} />}
      {turn.is_coming && (
        <p className="turn__state" role="status">
          <span className="spinner" aria-hidden />
          {last && !turn.answer
            ? t('assistant.reading', { what: toolNames([last])[0] ?? '' })
            : t('assistant.writing')}
        </p>
      )}
      {(isFailed || turn.error) && (
        <div className="turn__failed">
          <p>{turn.error ? problem({ code: turn.error }) : t('assistant.lost')}</p>
          {onRetry && (
            <Button size="small" onClick={onRetry}>
              {t('action.retry')}
            </Button>
          )}
        </div>
      )}
      {!turn.is_coming && turn.answer && names.length > 0 && (
        <p className="turn__sources">{t('assistant.sources', { names: names.join(', ') })}</p>
      )}
    </article>
  );
}

function Composer({
  initial = '',
  isBusy,
  onSend,
}: {
  initial?: string;
  isBusy: boolean;
  onSend: (text: string) => void;
}) {
  const [text, setText] = useState(initial);
  const isEmpty = text.trim().length < 2;

  function submit(event?: FormEvent) {
    event?.preventDefault();
    if (isBusy || isEmpty) return;
    setText('');
    onSend(text.trim());
  }

  return (
    <form className="composer" onSubmit={submit}>
      <textarea
        rows={1}
        maxLength={2000}
        aria-label={t('assistant.question')}
        placeholder={t('assistant.question')}
        value={text}
        onChange={({ target }) => setText(target.value)}
        onKeyDown={(event) => {
          // On a phone Enter is a new line: there the button is near.
          if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return;
          if (matchMedia('(pointer: coarse)').matches) return;
          event.preventDefault();
          submit();
        }}
      />
      <button
        type="submit"
        className="composer__send"
        disabled={isBusy || isEmpty}
        aria-label={t('assistant.send')}
        title={t('assistant.send')}
      >
        <SendHorizontal aria-hidden />
      </button>
    </form>
  );
}

// --- earlier conversations ------------------------------------------------

function Chats({
  current,
  onOpen,
}: {
  current: string | null;
  onOpen: (id: string | null) => void;
}) {
  const [isOpen, setOpen] = useState(false);
  const chats = $api.useQuery('get', '/assistant/chats');
  const list = (
    <ChatList
      chats={chats.data ?? []}
      current={current}
      onOpen={(id) => {
        setOpen(false);
        onOpen(id);
      }}
    />
  );
  return (
    <aside className="chats">
      <div className="chats__actions">
        <Button icon={Plus} disabled={!current} onClick={() => onOpen(null)}>
          {t('assistant.new')}
        </Button>
        <Button icon={History} onClick={() => setOpen(true)} disabled={!chats.data?.length}>
          {t('assistant.chats')}
        </Button>
      </div>
      <div className="chats__list">{list}</div>
      {isOpen && (
        <Dialog title={t('assistant.chats')} onClose={() => setOpen(false)}>
          {list}
        </Dialog>
      )}
    </aside>
  );
}

function ChatList({
  chats,
  current,
  onOpen,
}: {
  chats: Schema['ChatRead'][];
  current: string | null;
  onOpen: (id: string | null) => void;
}) {
  const { run } = useAction();

  async function remove({ id, title }: Schema['ChatRead']) {
    const isSure = await ask({
      title: t('common.deleteSure', { name: title }),
      text: t('assistant.deleteText'),
      action: t('action.delete'),
      isDangerous: true,
    });
    if (!isSure) return;
    const params = { path: { chat_id: id } };
    const isDone = await run(
      () => send(api.DELETE('/assistant/chats/{chat_id}', { params }), { isLeaving: true }),
      t('common.deleted'),
    );
    if (!isDone) return;
    if (id === current) onOpen(null);
    await queryClient.refetchQueries({ queryKey: ['get', '/assistant/chats'] });
  }

  return (
    <ul className="chat-list">
      {chats.map((chat) => (
        <li key={chat.id} data-current={chat.id === current || undefined}>
          <button
            type="button"
            aria-current={chat.id === current || undefined}
            onClick={() => onOpen(chat.id)}
          >
            {chat.title}
            <small>{formatMoment(chat.asked_at)}</small>
          </button>
          <IconButton icon={Trash2} label={t('action.delete')} onClick={() => remove(chat)} />
        </li>
      ))}
    </ul>
  );
}
