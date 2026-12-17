import { BookOpen, KeyRound, Pencil, Plus, Power, RotateCw, Send, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { $api, api, type Schema } from '@/api/client';
import { send } from '@/api/query';
import { t, type Key } from '@/i18n';
import { formatDate, formatMoment } from '@/i18n/format';
import { Button } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import { Checks, FormBody, TextField, useForm } from '@/ui/form';
import { LinkLine } from '@/ui/link-line';
import { Menu } from '@/ui/menu';
import { ask, toast, useAction } from '@/ui/overlays';
import { Chip, Empty, Load, Sheet, type Tone } from '@/ui/page';
import { Table } from '@/ui/table';

type ApiKey = Schema['ApiKeyRead'];
type Webhook = Schema['WebhookRead'];
type Delivery = Schema['DeliveryRead'];
type Event = Exclude<Schema['WebhookEvent'], 'ping'>;

const PERMISSIONS = [
  'groups.read',
  'students.read',
  'payments.read',
  'leads.read',
  'leads.manage',
] as const satisfies Schema['Permission'][];
type KeyPermission = (typeof PERMISSIONS)[number];

const EVENTS: Event[] = [
  'student.created',
  'student.updated',
  'enrollment.created',
  'enrollment.ended',
  'lesson.held',
  'payment.created',
  'payment.cancelled',
  'lead.created',
  'lead.updated',
];

const permissionName = (name: string) => t(`openApi.can.${name as KeyPermission}`);
const eventName = (name: string) => t(`openApi.event.${name as Event | 'ping'}`);

/** For the site, the bot or the bookkeeping program of a centre. */
export function OpenApiSettings() {
  return (
    <>
      <Keys />
      <Webhooks />
    </>
  );
}

/** What is shown only now. The dialog cannot be opened again. */
function Once({
  title,
  label,
  value,
  onClose,
}: {
  title: string;
  label: string;
  value: string;
  onClose: () => void;
}) {
  return (
    <Dialog title={title} onClose={onClose}>
      <div className="form">
        <p>{t('openApi.onceText')}</p>
        <LinkLine label={label} link={value} />
        <div className="form-actions">
          <Button variant="primary" onClick={onClose}>
            {t('openApi.onceDone')}
          </Button>
        </div>
      </div>
    </Dialog>
  );
}

// --- keys -----------------------------------------------------------------

function Keys() {
  const query = $api.useQuery('get', '/api-keys');
  const [isOpen, setOpen] = useState(false);
  const { run, isBusy } = useAction();

  async function end({ id, name }: ApiKey) {
    const isSure = await ask({
      title: t('openApi.endSure', { name }),
      text: t('openApi.endText'),
      action: t('openApi.end'),
      isDangerous: true,
    });
    if (!isSure) return;
    const params = { path: { api_key_id: id } };
    await run(() => send(api.DELETE('/api-keys/{api_key_id}', { params })), t('openApi.ended'));
  }

  return (
    <Sheet
      title={t('openApi.keys')}
      actions={
        <>
          <a
            className="button button--plain button--small"
            href="/api/open/v1/docs"
            target="_blank"
            rel="noreferrer"
          >
            <BookOpen aria-hidden />
            {t('openApi.docs')}
          </a>
          <Button size="small" icon={Plus} onClick={() => setOpen(true)}>
            {t('openApi.newKey')}
          </Button>
        </>
      }
    >
      <p className="muted">{t('openApi.keysText')}</p>
      <Load query={query}>
        {(rows) =>
          rows.length ? (
            <Table
              rows={rows}
              rowKey={(row) => row.id}
              columns={[
                {
                  title: t('openApi.name'),
                  cell: (row) => (
                    <>
                      {row.name}
                      <small className="cell-note">{row.starts_with}…</small>
                    </>
                  ),
                },
                {
                  title: t('openApi.can'),
                  cell: (row) => (
                    <ul className="reasons">
                      {row.permissions.map((name) => (
                        <li key={name}>{permissionName(name)}</li>
                      ))}
                    </ul>
                  ),
                },
                {
                  title: t('openApi.madeBy'),
                  isWideOnly: true,
                  cell: (row) => (
                    <>
                      {row.created_by?.name ?? '–'}
                      <small className="cell-note">{formatDate(row.created_at)}</small>
                    </>
                  ),
                },
                {
                  title: t('openApi.usedAt'),
                  cell: (row) => (row.used_at ? formatMoment(row.used_at) : t('openApi.never')),
                },
                {
                  title: t('action.manage'),
                  cell: (row) => (
                    <Button
                      size="small"
                      icon={Trash2}
                      isBusy={isBusy}
                      onClick={() => void end(row)}
                    >
                      {t('openApi.end')}
                    </Button>
                  ),
                },
              ]}
            />
          ) : (
            <Empty text={t('openApi.noKeys')} />
          )
        }
      </Load>
      {isOpen && <KeyDialog onClose={() => setOpen(false)} />}
    </Sheet>
  );
}

function KeyDialog({ onClose }: { onClose: () => void }) {
  const [made, setMade] = useState<string>();
  const form = useForm({ name: '', permissions: [] as string[] }, async (values) => {
    const body = { ...values, permissions: values.permissions as KeyPermission[] };
    setMade((await send(api.POST('/api-keys', { body }))).key);
  });
  if (made) {
    return (
      <Once
        title={t('openApi.keyMade')}
        label={t('openApi.key')}
        value={made}
        onClose={onClose}
      />
    );
  }
  return (
    <Dialog title={t('openApi.newKey')} onClose={onClose}>
      <FormBody form={form} action={t('openApi.makeKey')} onCancel={onClose}>
        <TextField
          form={form}
          name="name"
          label={t('openApi.name')}
          hint={t('openApi.nameHint')}
          minLength={2}
          maxLength={100}
          autoComplete="off"
          autoFocus
        />
        <Checks
          label={t('openApi.can')}
          options={PERMISSIONS.map((id) => ({ id, name: permissionName(id) }))}
          chosen={form.values.permissions}
          error={form.wrong('permissions')}
          onChange={(permissions) => form.set({ permissions })}
        />
        <p className="muted">{t('openApi.wholeCentre')}</p>
      </FormBody>
    </Dialog>
  );
}

// --- webhooks -------------------------------------------------------------

function Webhooks() {
  const query = $api.useQuery('get', '/webhooks');
  const [edited, setEdited] = useState<Webhook | 'new' | null>(null);
  const [journal, setJournal] = useState<Webhook | null>(null);
  const [secret, setSecret] = useState<string>();

  return (
    <Sheet
      title={t('openApi.hooks')}
      actions={
        <Button size="small" icon={Plus} onClick={() => setEdited('new')}>
          {t('openApi.newHook')}
        </Button>
      }
    >
      <p className="muted">{t('openApi.hooksText')}</p>
      <Load query={query}>
        {(rows) =>
          rows.length ? (
            <ul className="hooks">
              {rows.map((hook) => (
                <Hook
                  key={hook.id}
                  hook={hook}
                  onEdit={() => setEdited(hook)}
                  onJournal={() => setJournal(hook)}
                  onSecret={setSecret}
                />
              ))}
            </ul>
          ) : (
            <Empty text={t('openApi.noHooks')} />
          )
        }
      </Load>
      {edited && (
        <HookDialog
          hook={edited === 'new' ? undefined : edited}
          onSecret={setSecret}
          onClose={() => setEdited(null)}
        />
      )}
      {journal && <Journal hook={journal} onClose={() => setJournal(null)} />}
      {secret && (
        <Once
          title={t('openApi.secretMade')}
          label={t('openApi.secret')}
          value={secret}
          onClose={() => setSecret(undefined)}
        />
      )}
    </Sheet>
  );
}

function stateOf(hook: Webhook): [Tone, Key] {
  if (!hook.is_active) return ['off', 'openApi.hookOff'];
  return hook.failing_since ? ['warn', 'openApi.hookFailing'] : ['good', 'openApi.hookOn'];
}

function Hook({
  hook,
  onEdit,
  onJournal,
  onSecret,
}: {
  hook: Webhook;
  onEdit: () => void;
  onJournal: () => void;
  onSecret: (secret: string) => void;
}) {
  const { run, isBusy } = useAction();
  const params = { path: { hook_id: hook.id } };
  const [tone, state] = stateOf(hook);

  async function test() {
    await run(async () => {
      const { state, answer } = await send(api.POST('/webhooks/{hook_id}/test', { params }));
      const isGood = state === 'delivered';
      toast(
        isGood ? t('openApi.tested') : t('openApi.testFailed', { answer: say(answer) }),
        !isGood,
      );
    });
  }

  async function renew() {
    const isSure = await ask({
      title: t('openApi.renewSure'),
      text: t('openApi.renewText'),
      action: t('openApi.renew'),
      isDangerous: true,
    });
    if (!isSure) return;
    await run(async () => {
      onSecret((await send(api.POST('/webhooks/{hook_id}/secret', { params }))).secret);
    });
  }

  async function remove() {
    const isSure = await ask({
      title: t('openApi.removeSure'),
      text: hook.url,
      action: t('action.delete'),
      isDangerous: true,
    });
    if (isSure) {
      await run(() => send(api.DELETE('/webhooks/{hook_id}', { params })), t('common.deleted'));
    }
  }

  const turn = () =>
    run(
      () =>
        send(
          api.PATCH('/webhooks/{hook_id}', { params, body: { is_active: !hook.is_active } }),
        ),
      t(hook.is_active ? 'openApi.turnedOff' : 'openApi.turnedOn'),
    );

  return (
    <li>
      <div className="hooks__head">
        <h3>{hook.url}</h3>
        <Chip tone={tone}>{t(state)}</Chip>
      </div>
      <p className="muted">{hook.events.map(eventName).join(', ')}</p>
      {hook.failing_since && hook.is_active && (
        <p className="form-error">
          {t('openApi.failingText', {
            since: formatMoment(hook.failing_since),
            count: hook.waiting,
          })}
        </p>
      )}
      <div className="hooks__actions">
        <Button size="small" icon={Send} isBusy={isBusy} onClick={() => void test()}>
          {t('openApi.test')}
        </Button>
        <Button size="small" onClick={onJournal}>
          {t('openApi.journal')}
        </Button>
        <Menu
          label={t('action.manage')}
          actions={[
            { label: t('action.edit'), icon: Pencil, onSelect: onEdit },
            {
              label: t(hook.is_active ? 'openApi.turnOff' : 'openApi.turnOn'),
              icon: Power,
              onSelect: () => void turn(),
            },
            { label: t('openApi.renew'), icon: KeyRound, onSelect: () => void renew() },
            {
              label: t('action.delete'),
              icon: Trash2,
              isDangerous: true,
              onSelect: () => void remove(),
            },
          ]}
        />
      </div>
    </li>
  );
}

function HookDialog({
  hook,
  onSecret,
  onClose,
}: {
  hook?: Webhook;
  onSecret: (secret: string) => void;
  onClose: () => void;
}) {
  const form = useForm(
    { url: hook?.url ?? 'https://', events: (hook?.events ?? []) as string[] },
    async (values) => {
      const body = { ...values, events: values.events as Event[] };
      if (hook) {
        const params = { path: { hook_id: hook.id } };
        await send(api.PATCH('/webhooks/{hook_id}', { params, body }));
        toast(t('common.saved'));
      } else {
        onSecret((await send(api.POST('/webhooks', { body }))).secret);
      }
      onClose();
    },
  );
  return (
    <Dialog title={t(hook ? 'openApi.editHook' : 'openApi.newHook')} onClose={onClose}>
      <FormBody
        form={form}
        action={t(hook ? 'action.save' : 'openApi.addHook')}
        onCancel={onClose}
      >
        <TextField
          form={form}
          name="url"
          type="url"
          label={t('openApi.url')}
          hint={t('openApi.urlHint')}
          pattern="https://.+"
          maxLength={500}
          autoComplete="off"
          autoFocus
        />
        <Checks
          label={t('openApi.events')}
          options={EVENTS.map((id) => ({ id, name: eventName(id) }))}
          chosen={form.values.events}
          error={form.wrong('events')}
          onChange={(events) => form.set({ events })}
        />
      </FormBody>
    </Dialog>
  );
}

// --- what has been sent ---------------------------------------------------

const ANSWERS = ['timeout', 'unreachable', 'not_public'] as const;

/** "timeout" in words, "500" as it is. */
function say(answer: string | null): string {
  const known = ANSWERS.find((one) => one === answer);
  return known ? t(`openApi.answer.${known}`) : t('openApi.answered', { code: answer ?? '–' });
}

const STATES: Record<Delivery['state'], Tone> = {
  waiting: 'warn',
  delivered: 'good',
  failed: 'bad',
};

function Journal({ hook, onClose }: { hook: Webhook; onClose: () => void }) {
  const query = $api.useQuery('get', '/webhooks/{hook_id}/deliveries', {
    params: { path: { hook_id: hook.id }, query: { limit: 50 } },
  });
  const { run, isBusy } = useAction();
  const again = ({ id }: Delivery) =>
    run(
      () =>
        send(
          api.POST('/webhooks/deliveries/{delivery_id}/again', {
            params: { path: { delivery_id: id } },
          }),
        ),
      t('openApi.sentAgain'),
    );

  return (
    <Dialog isWide title={t('openApi.journal')} onClose={onClose}>
      <p className="muted">{hook.url}</p>
      <Load query={query}>
        {({ items }) =>
          items.length ? (
            <ul className="deliveries">
              {items.map((row) => (
                <li key={row.id}>
                  <details>
                    <summary>
                      <span>{eventName(row.event)}</span>
                      <time>{formatMoment(row.created_at)}</time>
                      <Chip tone={STATES[row.state]}>{t(`openApi.state.${row.state}`)}</Chip>
                    </summary>
                    {row.answer && <p>{say(row.answer)}</p>}
                    {row.state === 'waiting' && row.tries > 0 && (
                      <p>{t('openApi.nextTry', { at: formatMoment(row.next_try_at) })}</p>
                    )}
                    {row.body && <pre>{JSON.stringify(JSON.parse(row.body), null, 2)}</pre>}
                    {row.state !== 'waiting' && row.event !== 'ping' && (
                      <Button
                        size="small"
                        icon={RotateCw}
                        isBusy={isBusy}
                        onClick={() => void again(row)}
                      >
                        {t('openApi.again')}
                      </Button>
                    )}
                  </details>
                </li>
              ))}
            </ul>
          ) : (
            <Empty text={t('openApi.noNews')} />
          )
        }
      </Load>
    </Dialog>
  );
}
