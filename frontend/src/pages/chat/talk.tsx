import {
  ArrowDown,
  ArrowLeft,
  Bell,
  BellOff,
  ImagePlus,
  Pencil,
  SendHorizontal,
  Trash2,
  UsersRound,
  X,
} from 'lucide-react';
import {
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent,
  type UIEvent,
} from 'react';
import { Link } from 'react-router';
import { $api, api, type Schema } from '@/api/client';
import { useMe } from '@/api/me';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { formatDay, formatTime, localDay, today } from '@/i18n/format';
import { IconButton } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import { Menu, type MenuAction } from '@/ui/menu';
import { ask, toast, useAction } from '@/ui/overlays';
import { Failure, Loading } from '@/ui/page';
import { asFile, makeFit } from '@/ui/picture';
import { storedInTab } from '@/ui/storage';
import { GroupDialog, Initials } from './people';
import { joined, piecesOf } from './text';

type ChatPage = Schema['ChatPage'];
type Message = Schema['ChatMessageRead'];

const EVERY = 3000;
const ONE_BREATH = 5 * 60_000; // messages of one person in a row are one thought
const MAY_CHANGE = 60 * 60_000; // backend/apps/chat/service.py
const LARGEST = { width: 1600, height: 1600 };

/** One open conversation. It is asked for again and again while somebody looks at it. */
export function Talk({ id }: { id: string }) {
  const params = { path: { conversation_id: id } };
  const query = $api.useQuery(
    'get',
    '/chats/{conversation_id}',
    { params },
    { refetchInterval: EVERY, staleTime: 0 },
  );
  if (query.data) return <Open chat={query.data} />;
  return (
    <section className="talk">
      {query.error ? (
        <Failure error={query.error} onRetry={() => query.refetch()} />
      ) : (
        <Loading />
      )}
    </section>
  );
}

function Open({ chat }: { chat: ChatPage }) {
  const { membership_id: ownId } = useMe();
  const [known, setKnown] = useState(chat.messages);
  const [fresh, setFresh] = useState(chat.messages);
  const [hasEarlier, setHasEarlier] = useState(chat.has_earlier);
  const [edited, setEdited] = useState<Message | null>(null);
  if (chat.messages !== fresh) {
    setFresh(chat.messages);
    const next = joined(known, chat.messages);
    setKnown(next);
    if (next === chat.messages) setHasEarlier(chat.has_earlier);
  }
  useReading(chat, ownId);

  return (
    <section className="talk" aria-label={chat.name}>
      <Head chat={chat} />
      <Messages
        chat={chat}
        messages={known}
        hasEarlier={hasEarlier}
        onEarlier={(part) => {
          setKnown([...part.messages, ...known]);
          setHasEarlier(part.has_earlier);
        }}
        onEdit={setEdited}
      />
      {chat.can_write ? (
        <Composer
          key={edited?.id}
          chatId={chat.id}
          edited={edited}
          onEnd={() => setEdited(null)}
        />
      ) : (
        <p className="talk__closed">{t('error.chat_closed')}</p>
      )}
    </section>
  );
}

/** What is on the screen of somebody who looks at it has been read. */
function useReading(chat: ChatPage, ownId: string) {
  const last = chat.messages.at(-1)?.number ?? 0;
  const read = chat.people.find(({ id }) => id === ownId)?.read_number ?? last;
  useEffect(() => {
    if (last <= read) return;
    function tell() {
      if (document.visibilityState !== 'visible') return;
      document.removeEventListener('visibilitychange', tell);
      const params = { path: { conversation_id: chat.id } };
      const body = { read_number: last };
      // If it is lost, the next message or the next visit tells it.
      send(api.PATCH('/chats/{conversation_id}/own', { params, body })).catch(() => null);
    }
    document.addEventListener('visibilitychange', tell);
    tell();
    return () => document.removeEventListener('visibilitychange', tell);
  }, [chat.id, last, read]);
}

function Head({ chat }: { chat: ChatPage }) {
  const { membership_id: ownId } = useMe();
  const { run } = useAction();
  const [isOpen, setOpen] = useState(false);
  const here = chat.people.filter(({ is_here }) => is_here);
  const other = chat.people.find(({ id }) => id !== ownId);
  const about = chat.is_group
    ? t('chat.people', { count: here.length })
    : (other?.roles.join(', ') ?? '');

  function mute() {
    const params = { path: { conversation_id: chat.id } };
    const body = { is_muted: !chat.is_muted };
    return run(
      () => send(api.PATCH('/chats/{conversation_id}/own', { params, body })),
      t(chat.is_muted ? 'chat.unmuted' : 'chat.mutedDone'),
    );
  }

  const actions: MenuAction[] = [
    {
      label: t(chat.is_muted ? 'chat.unmute' : 'chat.mute'),
      icon: chat.is_muted ? Bell : BellOff,
      onSelect: mute,
    },
  ];
  if (chat.is_group)
    actions.unshift({
      label: t('chat.about'),
      icon: UsersRound,
      onSelect: () => setOpen(true),
    });
  return (
    <header className="talk__head">
      <Link to="/chat" className="talk__back" aria-label={t('chat.back')}>
        <ArrowLeft aria-hidden />
      </Link>
      <Initials name={chat.name} isGroup={chat.is_group} />
      <div>
        <h2>{chat.name}</h2>
        <p>{about}</p>
      </div>
      <Menu label={t('action.manage')} actions={actions} />
      {isOpen && <GroupDialog chat={chat} onClose={() => setOpen(false)} />}
    </header>
  );
}

function Messages({
  chat,
  messages,
  hasEarlier,
  onEarlier,
  onEdit,
}: {
  chat: ChatPage;
  messages: Message[];
  hasEarlier: boolean;
  onEarlier: (part: Schema['EarlierMessages']) => void;
  onEdit: (message: Message) => void;
}) {
  const { membership_id: ownId } = useMe();
  const { run, isBusy } = useAction();
  const box = useRef<HTMLDivElement>(null);
  const [isAway, setAway] = useState(false);
  const names = new Map(chat.people.map(({ id, name }) => [id, name]));
  const last = messages.at(-1);
  const isOwnLast = last?.author_id === ownId;

  // The box begins at its end, so 0 is the newest message.
  const toEnd = () => box.current?.scrollTo({ top: 0 });
  useEffect(() => {
    if (isOwnLast) toEnd();
  }, [last?.number, isOwnLast]);

  function earlier() {
    const before = messages[0]?.number;
    if (!before) return;
    return run(async () => {
      const { data, error } = await api.GET('/chats/{conversation_id}/messages', {
        params: { path: { conversation_id: chat.id }, query: { before } },
      });
      if (!data) throw error;
      onEarlier(data);
    });
  }

  return (
    <div
      className="talk__box"
      ref={box}
      tabIndex={0}
      role="log"
      aria-label={t('chat.messages')}
      onScroll={({ currentTarget }: UIEvent<HTMLElement>) =>
        setAway(currentTarget.scrollTop < -300)
      }
    >
      <div className="talk__messages">
        {hasEarlier && (
          <button type="button" className="talk__earlier" disabled={isBusy} onClick={earlier}>
            {t('chat.earlier')}
          </button>
        )}
        {!messages.length && <p className="talk__hint">{t('chat.begin')}</p>}
        {messages.map((message, index) => {
          const before = messages[index - 1];
          const day = localDay(message.created_at);
          const isNewDay = !before || localDay(before.created_at) !== day;
          const goesOn =
            !isNewDay &&
            before.author_id === message.author_id &&
            Date.parse(message.created_at) - Date.parse(before.created_at) < ONE_BREATH;
          return (
            <div key={message.id}>
              {isNewDay && (
                <p className="talk__day">
                  <span>{day === today() ? t('day.today') : formatDay(day)}</span>
                </p>
              )}
              <Bubble
                chat={chat}
                message={message}
                author={
                  chat.is_group && !goesOn && message.author_id !== ownId
                    ? names.get(message.author_id)
                    : undefined
                }
                isOwn={message.author_id === ownId}
                goesOn={goesOn}
                onEdit={() => onEdit(message)}
              />
            </div>
          );
        })}
        {last && isOwnLast && !last.is_erased && (
          <p className="talk__seen">{seenBy(chat, last, ownId)}</p>
        )}
      </div>
      {isAway && (
        <button
          type="button"
          className="talk__end"
          onClick={toEnd}
          aria-label={t('chat.toEnd')}
        >
          <ArrowDown aria-hidden />
        </button>
      )}
    </div>
  );
}

function seenBy(chat: ChatPage, message: Message, ownId: string): string {
  const others = chat.people.filter(({ id, is_here }) => is_here && id !== ownId);
  const seen = others.filter(({ read_number }) => read_number >= message.number).length;
  if (!seen) return t('chat.sent');
  if (seen === others.length) return t(chat.is_group ? 'chat.seenByAll' : 'chat.seen');
  return t('chat.seenBy', { count: seen });
}

function Bubble({
  chat,
  message,
  author,
  isOwn,
  goesOn,
  onEdit,
}: {
  chat: ChatPage;
  message: Message;
  author?: string;
  isOwn: boolean;
  goesOn: boolean;
  onEdit: () => void;
}) {
  const { run } = useAction();

  async function erase() {
    const isSure = await ask({
      title: t('chat.eraseSure'),
      text: t('chat.eraseText'),
      action: t('action.delete'),
      isDangerous: true,
    });
    if (!isSure) return;
    const path = { conversation_id: chat.id, chat_message_id: message.id };
    await run(
      () =>
        send(
          api.DELETE('/chats/{conversation_id}/messages/{chat_message_id}', {
            params: { path },
          }),
        ),
      t('chat.erased'),
    );
  }

  const actions: MenuAction[] = [];
  if (isOwn && !message.is_erased) {
    const isFresh = Date.now() - Date.parse(message.created_at) < MAY_CHANGE;
    if (isFresh && chat.can_write && message.text)
      actions.push({ label: t('action.edit'), icon: Pencil, onSelect: onEdit });
    actions.push({
      label: t('action.delete'),
      icon: Trash2,
      isDangerous: true,
      onSelect: erase,
    });
  }
  return (
    <article
      className="bubble"
      data-own={isOwn || undefined}
      data-next={goesOn || undefined}
      data-erased={message.is_erased || undefined}
    >
      <Menu label={t('action.manage')} actions={actions} />
      <div className="bubble__body">
        {author && <strong>{author}</strong>}
        {message.picture_url && <Picture chatId={chat.id} url={message.picture_url} />}
        {message.is_erased ? (
          <p>{t('chat.erased')}</p>
        ) : (
          message.text && <Words text={message.text} />
        )}
        <small>
          {message.edited_at && !message.is_erased && `${t('chat.edited')} `}
          <time dateTime={message.created_at}>{formatTime(message.created_at)}</time>
        </small>
      </div>
    </article>
  );
}

function Words({ text }: { text: string }) {
  return (
    <p>
      {piecesOf(text).map((piece, index) =>
        piece.href === undefined ? (
          piece.text
        ) : piece.isOurs ? (
          <Link key={index} to={piece.href}>
            {piece.text}
          </Link>
        ) : (
          <a key={index} href={piece.href} target="_blank" rel="noreferrer">
            {piece.text}
          </a>
        ),
      )}
    </p>
  );
}

/** Asked for with the token, so it opens in Telegram as well. */
function Picture({ chatId, url }: { chatId: string; url: string }) {
  const [shown, setShown] = useState<string | null>(null);
  const [isLarge, setLarge] = useState(false);
  const pictureId = url.split('/').at(-1) ?? '';
  useEffect(() => {
    let address: string | null = null;
    let isGone = false;
    const path = { conversation_id: chatId, chat_picture_id: pictureId };
    api
      .GET('/chats/{conversation_id}/pictures/{chat_picture_id}', {
        params: { path },
        parseAs: 'blob',
      })
      .then(({ data }) => {
        if (!data || isGone) return;
        address = URL.createObjectURL(data as Blob);
        setShown(address);
      })
      .catch(() => null);
    return () => {
      isGone = true;
      if (address) URL.revokeObjectURL(address);
    };
  }, [chatId, pictureId]);
  if (!shown) return <span className="bubble__picture" aria-hidden />;
  return (
    <>
      <button type="button" className="bubble__picture" onClick={() => setLarge(true)}>
        <img src={shown} alt={t('chat.picture')} />
      </button>
      {isLarge && (
        <Dialog title={t('chat.picture')} isWide onClose={() => setLarge(false)}>
          <img className="large-picture" src={shown} alt="" />
        </Dialog>
      )}
    </>
  );
}

function Composer({
  chatId,
  edited,
  onEnd,
}: {
  chatId: string;
  edited: Message | null;
  onEnd: () => void;
}) {
  const draft = `tizm.chat.${chatId}`;
  const [text, setText] = useState(edited?.text ?? storedInTab.get(draft) ?? '');
  const { run, isBusy } = useAction();
  const file = useRef<HTMLInputElement>(null);
  const isEmpty = !text.trim();

  function type(value: string) {
    setText(value);
    if (!edited) storedInTab.set(draft, value || null);
  }

  async function submit(event?: FormEvent) {
    event?.preventDefault();
    if (isBusy || isEmpty) return;
    const path = { conversation_id: chatId };
    const body = { text: text.trim() };
    const isDone = await run(() =>
      edited
        ? send(
            api.PATCH('/chats/{conversation_id}/messages/{chat_message_id}', {
              params: { path: { ...path, chat_message_id: edited.id } },
              body,
            }),
          )
        : send(api.POST('/chats/{conversation_id}/messages', { params: { path }, body })),
    );
    if (!isDone) return;
    type('');
    if (edited) onEnd();
  }

  async function sendPicture(chosen: File) {
    let picture: Blob;
    try {
      picture = await makeFit(chosen, LARGEST);
    } catch {
      toast(t('error.not_a_picture'), true);
      return;
    }
    const params = { path: { conversation_id: chatId } };
    await run(() =>
      send(
        api.POST('/chats/{conversation_id}/pictures', { params, ...asFile(picture) } as never),
      ),
    );
  }

  function onKeyDown(event: KeyboardEvent) {
    if (event.key === 'Escape' && edited) onEnd();
    // On a phone Enter is a new line: there the button is near.
    if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return;
    if (matchMedia('(pointer: coarse)').matches) return;
    event.preventDefault();
    submit();
  }

  return (
    <div className="talk__write">
      {edited && (
        <p className="talk__editing">
          <Pencil aria-hidden />
          {t('chat.editing')}
          <IconButton icon={X} label={t('action.back')} onClick={onEnd} />
        </p>
      )}
      <form className="composer" onSubmit={submit}>
        {!edited && (
          <>
            <IconButton
              icon={ImagePlus}
              label={t('chat.sendPicture')}
              disabled={isBusy}
              onClick={() => file.current?.click()}
            />
            <input
              ref={file}
              type="file"
              accept="image/*"
              hidden
              onChange={({ target }) => {
                const [chosen] = target.files ?? [];
                if (chosen) void sendPicture(chosen);
                target.value = '';
              }}
            />
          </>
        )}
        <textarea
          rows={1}
          maxLength={4000}
          aria-label={t('chat.write')}
          placeholder={t('chat.write')}
          value={text}
          autoFocus={edited !== null}
          readOnly={isBusy}
          onChange={({ target }) => type(target.value)}
          onKeyDown={onKeyDown}
        />
        <button
          type="submit"
          className="composer__send"
          disabled={isBusy || isEmpty}
          aria-label={t(edited ? 'action.save' : 'chat.send')}
          title={t(edited ? 'action.save' : 'chat.send')}
        >
          <SendHorizontal aria-hidden />
        </button>
      </form>
    </div>
  );
}
