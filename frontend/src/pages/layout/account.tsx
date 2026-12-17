import { KeyRound, LogOut } from 'lucide-react';
import { useState } from 'react';
import { Link, useNavigate } from 'react-router';
import { api, setTokens } from '@/api/client';
import { chooseBranch } from '@/api/lists';
import { startSession, useMe } from '@/api/me';
import { send } from '@/api/query';
import { signIn, useTelegram } from '@/api/telegram';
import { LANGUAGES, language, setLanguage, t, type Language } from '@/i18n';
import { stopNotifying } from '@/offline/device';
import { DeviceSettings } from '@/offline/settings';
import { launch } from '@/telegram';
import { Button } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import { Field, FormBody, TextField, useForm } from '@/ui/form';
import { toast, useAction } from '@/ui/overlays';

export function Account() {
  const { user, roles } = useMe();
  const [isOpen, setOpen] = useState(false);
  return (
    <>
      <button type="button" className="account" onClick={() => setOpen(true)}>
        <span className="account__initials" aria-hidden>
          {user.first_name.charAt(0)}
          {user.last_name.charAt(0)}
        </span>
        <span className="account__text">
          <strong>
            {user.first_name} {user.last_name}
          </strong>
          <small>{roles.map((role) => role.name).join(', ')}</small>
        </span>
      </button>
      {isOpen && <AccountDialog onClose={() => setOpen(false)} />}
    </>
  );
}

function AccountDialog({ onClose }: { onClose: () => void }) {
  const me = useMe();
  const navigate = useNavigate();
  const { run, isBusy } = useAction();
  const family = useTelegram().data?.family;
  const [isChangingPassword, setChangingPassword] = useState(false);
  if (isChangingPassword) return <PasswordDialog onClose={onClose} />;

  async function switchTo(membershipId: string, roleId: string | null) {
    await run(async () => {
      const body = { membership_id: membershipId, role_id: roleId };
      if (launch) {
        const { access_token } = await send(api.POST('/auth/switch', { body }));
        setTokens({ staff: access_token });
      } else await send(api.PUT('/auth/session', { body }));
      if (membershipId !== me.membership_id) chooseBranch(null);
      navigate('/today');
      await startSession();
    });
  }

  async function logOut() {
    await run(async () => {
      // The next one to log in here must not read what was meant for this person.
      await stopNotifying().catch(() => null);
      await send(api.DELETE('/auth/session'));
      navigate('/login');
      await startSession();
    });
  }

  const here = me.memberships.find(({ membership_id }) => membership_id === me.membership_id);
  const activeRole = me.roles.length === 1 ? me.roles[0]?.id : '';
  return (
    <Dialog title={t('menu.account')} onClose={onClose}>
      <div className="form">
        {me.memberships.length > 1 && (
          <Field label={t('account.centre')}>
            {(attributes) => (
              <select
                {...attributes}
                disabled={isBusy}
                value={me.membership_id}
                onChange={(event) => switchTo(event.target.value, null)}
              >
                {me.memberships.map(({ membership_id, centre }) => (
                  <option key={membership_id} value={membership_id}>
                    {centre.name}
                  </option>
                ))}
              </select>
            )}
          </Field>
        )}
        {here && here.roles.length > 1 && (
          <Field label={t('account.role')}>
            {(attributes) => (
              <select
                {...attributes}
                disabled={isBusy}
                value={activeRole}
                onChange={(event) => switchTo(me.membership_id, event.target.value || null)}
              >
                <option value="">{t('account.allRoles')}</option>
                {here.roles.map(({ id, name }) => (
                  <option key={id} value={id}>
                    {name}
                  </option>
                ))}
              </select>
            )}
          </Field>
        )}
        <LanguageField />
        <DeviceSettings />
        {family && <Link to="/family">{t('telegram.family')}</Link>}
        <div className="form-actions">
          <Button icon={KeyRound} onClick={() => setChangingPassword(true)}>
            {t(me.has_password ? 'account.password' : 'account.setPassword')}
          </Button>
          {!launch && (
            <Button icon={LogOut} isBusy={isBusy} onClick={logOut}>
              {t('account.logout')}
            </Button>
          )}
        </div>
      </div>
    </Dialog>
  );
}

export function LanguageField() {
  return (
    <Field label={t('account.language')}>
      {(attributes) => (
        <select
          {...attributes}
          value={language}
          onChange={(event) => setLanguage(event.target.value as Language)}
        >
          {Object.entries(LANGUAGES).map(([code, name]) => (
            <option key={code} value={code}>
              {name}
            </option>
          ))}
        </select>
      )}
    </Field>
  );
}

function PasswordDialog({ onClose }: { onClose: () => void }) {
  const { has_password, can_set_password: isFree } = useMe();
  const action = t(has_password ? 'account.password' : 'account.setPassword');
  const form = useForm({ current: '', new: '' }, async (values) => {
    const body = isFree ? { new: values.new } : values;
    await send(api.PUT('/auth/password', { body }));
    if (launch) await signIn(true);
    // The session is new, and so is its CSRF token.
    await startSession();
    toast(t(has_password ? 'account.passwordChanged' : 'account.passwordSet'));
    onClose();
  });
  return (
    <Dialog title={action} onClose={onClose}>
      <FormBody form={form} action={action} onCancel={onClose}>
        {!isFree && (
          <TextField
            form={form}
            name="current"
            label={t('account.currentPassword')}
            type="password"
            autoComplete="current-password"
          />
        )}
        <TextField
          form={form}
          name="new"
          label={t('account.newPassword')}
          hint={t(has_password ? 'account.passwordHint' : 'account.setPasswordHint')}
          type="password"
          autoComplete="new-password"
          minLength={8}
        />
      </FormBody>
    </Dialog>
  );
}
