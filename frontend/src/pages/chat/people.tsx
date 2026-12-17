import { Check, LogOut, Pencil, Search, UserMinus, UserPlus, UsersRound } from 'lucide-react';
import { useState } from 'react';
import { useNavigate } from 'react-router';
import { $api, api, type Schema } from '@/api/client';
import { useMe } from '@/api/me';
import { queryClient, send } from '@/api/query';
import { t } from '@/i18n';
import { Button, IconButton } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import { FormBody, TextField, useForm } from '@/ui/form';
import { ask, toast, useAction } from '@/ui/overlays';
import { Chip, Empty, Load } from '@/ui/page';

type Person = Schema['Colleague'];
type ChatPage = Schema['ChatPage'];

export function Initials({ name, isGroup }: { name: string; isGroup?: boolean }) {
  const letters = name.split(' ').slice(0, 2);
  return (
    <span className="initials" data-group={isGroup || undefined} aria-hidden>
      {isGroup ? <UsersRound /> : letters.map((word) => word.charAt(0)).join('')}
    </span>
  );
}

/** Search by name or by role. With `chosen` several people can be taken. */
function People({
  without = [],
  chosen,
  onPick,
}: {
  without?: string[];
  chosen?: string[];
  onPick: (person: Person) => void;
}) {
  const query = $api.useQuery('get', '/chats/people');
  const [typed, setTyped] = useState('');
  const word = typed.trim().toLowerCase();
  return (
    <>
      <div className="search people__search">
        <Search aria-hidden />
        <input
          type="search"
          autoFocus
          placeholder={t('chat.search')}
          aria-label={t('chat.search')}
          value={typed}
          onChange={({ target }) => setTyped(target.value)}
        />
      </div>
      <Load query={query}>
        {(everybody) => {
          const people = everybody.filter(
            ({ id, name, roles }) =>
              !without.includes(id) && [name, ...roles].join(' ').toLowerCase().includes(word),
          );
          if (!people.length) return <Empty text={t('chat.nobody')} />;
          return (
            <ul className="members">
              {people.map((person) => {
                const isChosen = chosen?.includes(person.id);
                return (
                  <li key={person.id}>
                    <button
                      type="button"
                      aria-pressed={chosen && isChosen}
                      onClick={() => onPick(person)}
                    >
                      <Initials name={person.name} />
                      <span>
                        {person.name}
                        <small>{person.roles.join(', ')}</small>
                      </span>
                      {isChosen && <Check aria-hidden />}
                    </button>
                  </li>
                );
              })}
            </ul>
          );
        }}
      </Load>
    </>
  );
}

const toggled = (ids: string[], id: string) =>
  ids.includes(id) ? ids.filter((one) => one !== id) : [...ids, id];

export function NewChat({ onClose }: { onClose: () => void }) {
  const [isGroup, setGroup] = useState(false);
  const navigate = useNavigate();
  const { run } = useAction();

  async function open(people: string[], name: string | null) {
    const chat = await send(api.POST('/chats', { body: { people, name } }));
    onClose();
    navigate(`/chat?with=${chat.id}`);
  }

  if (isGroup) return <NewGroup onClose={onClose} onMake={open} />;
  return (
    <Dialog title={t('chat.new')} onClose={onClose}>
      <div className="form">
        <Button icon={UsersRound} onClick={() => setGroup(true)}>
          {t('chat.newGroup')}
        </Button>
        <People onPick={({ id }) => run(() => open([id], null))} />
      </div>
    </Dialog>
  );
}

function NewGroup({
  onClose,
  onMake,
}: {
  onClose: () => void;
  onMake: (people: string[], name: string) => Promise<void>;
}) {
  const [chosen, setChosen] = useState<string[]>([]);
  const form = useForm({ name: '' }, async ({ name }) => {
    if (!chosen.length) return toast(t('error.chat_needs_people'), true);
    await onMake(chosen, name);
  });
  return (
    <Dialog title={t('chat.newGroup')} onClose={onClose}>
      <FormBody form={form} action={t('chat.makeGroup')} onCancel={onClose}>
        <TextField
          form={form}
          name="name"
          label={t('chat.groupName')}
          maxLength={80}
          required
        />
        <p className="muted">{t('chat.chosen', { count: chosen.length })}</p>
        <People chosen={chosen} onPick={({ id }) => setChosen(toggled(chosen, id))} />
      </FormBody>
    </Dialog>
  );
}

/** Who is in the group. Who manages it changes it, everybody may leave. */
export function GroupDialog({ chat, onClose }: { chat: ChatPage; onClose: () => void }) {
  const me = useMe();
  const navigate = useNavigate();
  const { run, isBusy } = useAction();
  const [step, setStep] = useState<'people' | 'add' | 'name'>('people');
  const here = chat.people.filter(({ is_here }) => is_here);
  const path = { conversation_id: chat.id };
  if (step === 'add')
    return <AddPeople chat={chat} here={here.map(({ id }) => id)} onClose={onClose} />;
  if (step === 'name') return <Rename chat={chat} onClose={onClose} />;

  async function remove(id: string, name: string) {
    const isSure = await ask({
      title: t('chat.removeSure', { name }),
      text: t('chat.removeText'),
      action: t('chat.remove'),
      isDangerous: true,
    });
    if (!isSure) return;
    const params = { path: { ...path, member_id: id } };
    await run(
      () => send(api.DELETE('/chats/{conversation_id}/people/{member_id}', { params })),
      t('chat.removed'),
    );
  }

  async function leave() {
    const isSure = await ask({
      title: t('chat.leaveSure', { name: chat.name }),
      text: t('chat.leaveText'),
      action: t('chat.leave'),
      isDangerous: true,
    });
    if (!isSure) return;
    const params = { path: { ...path, member_id: me.membership_id } };
    const isDone = await run(
      () =>
        send(api.DELETE('/chats/{conversation_id}/people/{member_id}', { params }), {
          isLeaving: true,
        }),
      t('chat.left'),
    );
    if (!isDone) return;
    navigate('/chat', { replace: true });
    // The list next to it stays on the screen.
    await queryClient.invalidateQueries({ queryKey: ['get', '/chats'] });
  }

  return (
    <Dialog title={chat.name} onClose={onClose}>
      <div className="form">
        {chat.is_admin && (
          <div className="form-actions">
            <Button icon={UserPlus} onClick={() => setStep('add')}>
              {t('chat.add')}
            </Button>
            <Button icon={Pencil} onClick={() => setStep('name')}>
              {t('chat.rename')}
            </Button>
          </div>
        )}
        <ul className="members">
          {here.map((person) => (
            <li key={person.id}>
              <Initials name={person.name} />
              <span>
                {person.name}
                <small>{person.roles.join(', ')}</small>
              </span>
              {person.is_admin && <Chip>{t('chat.admin')}</Chip>}
              {chat.is_admin && person.id !== me.membership_id && (
                <IconButton
                  icon={UserMinus}
                  label={t('chat.remove')}
                  disabled={isBusy}
                  onClick={() => remove(person.id, person.name)}
                />
              )}
            </li>
          ))}
        </ul>
        <div className="form-actions">
          <Button icon={LogOut} isBusy={isBusy} onClick={leave}>
            {t('chat.leave')}
          </Button>
        </div>
      </div>
    </Dialog>
  );
}

function AddPeople({
  chat,
  here,
  onClose,
}: {
  chat: ChatPage;
  here: string[];
  onClose: () => void;
}) {
  const [chosen, setChosen] = useState<string[]>([]);
  const { run, isBusy } = useAction();

  async function add() {
    const isDone = await run(
      () =>
        send(
          api.POST('/chats/{conversation_id}/people', {
            params: { path: { conversation_id: chat.id } },
            body: { people: chosen },
          }),
        ),
      t('chat.added'),
    );
    if (isDone) onClose();
  }

  return (
    <Dialog title={t('chat.add')} onClose={onClose}>
      <div className="form">
        <p className="muted">{t('chat.addText')}</p>
        <People
          without={here}
          chosen={chosen}
          onPick={({ id }) => setChosen(toggled(chosen, id))}
        />
        <div className="form-actions">
          <Button variant="primary" disabled={!chosen.length} isBusy={isBusy} onClick={add}>
            {t('chat.addChosen', { count: chosen.length })}
          </Button>
        </div>
      </div>
    </Dialog>
  );
}

function Rename({ chat, onClose }: { chat: ChatPage; onClose: () => void }) {
  const form = useForm({ name: chat.name }, async (body) => {
    const params = { path: { conversation_id: chat.id } };
    await send(api.PATCH('/chats/{conversation_id}', { params, body }));
    toast(t('common.saved'));
    onClose();
  });
  return (
    <Dialog title={t('chat.rename')} onClose={onClose}>
      <FormBody form={form} action={t('action.save')} onCancel={onClose}>
        <TextField
          form={form}
          name="name"
          label={t('chat.groupName')}
          maxLength={80}
          required
        />
      </FormBody>
    </Dialog>
  );
}
