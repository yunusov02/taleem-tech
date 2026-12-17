import { Pencil, Plus, Trash2, Unplug } from 'lucide-react';
import { useState } from 'react';
import { $api, api, type Schema } from '@/api/client';
import { useColleagues } from '@/api/lists';
import { ME, queryClient, send } from '@/api/query';
import { t } from '@/i18n';
import { formatMoment } from '@/i18n/format';
import { Button, IconButton } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import { CheckField, FormBody, TextField, useForm } from '@/ui/form';
import { LinkLine } from '@/ui/link-line';
import { ask, toast, useAction } from '@/ui/overlays';
import { Load, Sheet } from '@/ui/page';

type Line = Schema['LineRead'];

/** The menu and the links with numbers depend on it. */
const refreshMe = () => queryClient.invalidateQueries({ queryKey: ME });

export function TelephoneSettings() {
  const [isOpen, setOpen] = useState(false);
  const query = $api.useQuery('get', '/phone-line');
  return (
    <Load query={query}>
      {(line) => (
        <>
          <Sheet
            title={t('settings.telephone')}
            actions={
              <Button
                size="small"
                icon={line ? Pencil : undefined}
                onClick={() => setOpen(true)}
              >
                {t(line ? 'action.edit' : 'phone.connect')}
              </Button>
            }
          >
            {line ? <Connected line={line} /> : <p className="muted">{t('phone.about')}</p>}
          </Sheet>
          {line && <Extensions key={line.extensions.length} line={line} />}
          {isOpen && <LineDialog line={line ?? undefined} onClose={() => setOpen(false)} />}
        </>
      )}
    </Load>
  );
}

function Connected({ line }: { line: Line }) {
  const { run, isBusy } = useAction();

  async function disconnect() {
    const isSure = await ask({
      title: t('phone.disconnectSure'),
      text: t('phone.disconnectText'),
      action: t('phone.disconnect'),
      isDangerous: true,
    });
    if (!isSure) return;
    const isDone = await run(() => send(api.DELETE('/phone-line')), t('phone.disconnected'));
    if (isDone) await refreshMe();
  }

  return (
    <div className="phone-line">
      <p>
        {line.last_call_at
          ? t('phone.lastCall', { moment: formatMoment(line.last_call_at) })
          : t('phone.noCalls')}
      </p>
      <LinkLine label={t('phone.hook')} link={line.hook_url} />
      <p className="muted">{t('phone.hookHint')}</p>
      <p className="muted">{t('phone.recordHint')}</p>
      <Button size="small" icon={Unplug} isBusy={isBusy} onClick={() => void disconnect()}>
        {t('phone.disconnect')}
      </Button>
    </div>
  );
}

function LineDialog({ line, onClose }: { line?: Line; onClose: () => void }) {
  const form = useForm(
    { domain: line?.domain ?? '', secret: '', makes_leads: line?.makes_leads ?? true },
    async ({ secret, ...values }) => {
      await send(api.PUT('/phone-line', { body: { ...values, ...(secret && { secret }) } }));
      await refreshMe();
      toast(t(line ? 'common.saved' : 'phone.connected'));
      onClose();
    },
  );
  // The old key does not open another address.
  const isSame = line?.domain === form.values.domain;
  return (
    <Dialog title={t('settings.telephone')} onClose={onClose}>
      <FormBody
        form={form}
        action={t(line ? 'action.save' : 'phone.connect')}
        onCancel={onClose}
      >
        <p className="muted">{t('phone.whereHint')}</p>
        <TextField
          form={form}
          name="domain"
          label={t('phone.domain')}
          placeholder="pbx12345.onpbx.ru"
          maxLength={100}
          autoComplete="off"
          autoFocus
        />
        <TextField
          form={form}
          name="secret"
          type="password"
          label={t('phone.secret')}
          hint={isSame ? t('online.secretKept') : undefined}
          isOptional={isSame}
          minLength={4}
          maxLength={200}
          autoComplete="new-password"
        />
        <CheckField
          form={form}
          name="makes_leads"
          label={t('phone.makesLeads')}
          hint={t('phone.makesLeadsHint')}
        />
      </FormBody>
    </Dialog>
  );
}

type Row = { key: number; member: string; extension: string };
let lastKey = 0;
const newRow = (member = '', extension = ''): Row => ({ key: ++lastKey, member, extension });

/** Without it nobody sees who is calling. */
function Extensions({ line }: { line: Line }) {
  const colleagues = useColleagues();
  const form = useForm(
    { rows: line.extensions.map(({ member, extension }) => newRow(member.id, extension)) },
    async ({ rows }) => {
      const body = rows.map((row) => ({
        membership_id: row.member,
        extension: row.extension,
      }));
      await send(api.PUT('/phone-line/extensions', { body }));
      await refreshMe();
      toast(t('common.saved'));
    },
  );
  const { rows } = form.values;
  const change = (key: number, changes: Partial<Row>) =>
    form.set({ rows: rows.map((row) => (row.key === key ? { ...row, ...changes } : row)) });

  return (
    <Sheet title={t('phone.extensions')}>
      <p className="muted">{t('phone.extensionsHint')}</p>
      <FormBody
        form={form}
        action={t('action.save')}
        other={
          <Button icon={Plus} onClick={() => form.set({ rows: [...rows, newRow()] })}>
            {t('phone.addExtension')}
          </Button>
        }
      >
        <ul className="extensions">
          {rows.map((row) => (
            <li key={row.key}>
              <select
                required
                aria-label={t('call.member')}
                value={row.member}
                onChange={({ target }) => change(row.key, { member: target.value })}
              >
                <option value="">{t('action.choose')}</option>
                {colleagues.map(({ id, name }) => (
                  <option
                    key={id}
                    value={id}
                    disabled={id !== row.member && rows.some(({ member }) => member === id)}
                  >
                    {name}
                  </option>
                ))}
              </select>
              <input
                required
                inputMode="numeric"
                pattern="\d{2,5}"
                maxLength={5}
                placeholder="101"
                aria-label={t('phone.extension')}
                value={row.extension}
                onChange={({ target }) =>
                  change(row.key, { extension: target.value.replace(/\D/g, '') })
                }
              />
              <IconButton
                icon={Trash2}
                label={t('action.delete')}
                onClick={() => form.set({ rows: rows.filter(({ key }) => key !== row.key) })}
              />
            </li>
          ))}
        </ul>
      </FormBody>
    </Sheet>
  );
}
