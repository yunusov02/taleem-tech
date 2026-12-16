import { useState } from 'react';
import { useNavigate } from 'react-router';
import { $api, api, type Schema } from '@/api/client';
import { useBranches } from '@/api/lists';
import { useMe } from '@/api/me';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { today } from '@/i18n/format';
import { Dialog } from '@/ui/dialog';
import { FormBody, orNull, PhoneField, TextField, useForm } from '@/ui/form';
import { toast } from '@/ui/overlays';
import { Segments } from '@/ui/page';

type Staff = Schema['StaffRead'];

export function useRoles() {
  return $api.useQuery('get', '/roles').data ?? [];
}

/** A few of many, all of them visible. */
function Checks({
  label,
  options,
  chosen,
  error,
  onChange,
}: {
  label: string;
  options: { id: string; name: string }[];
  chosen: string[];
  error?: string;
  onChange: (chosen: string[]) => void;
}) {
  return (
    <fieldset className="field choice">
      <legend>{label}</legend>
      <div className="choice__options">
        {options.map(({ id, name }) => (
          <label key={id}>
            <input
              type="checkbox"
              checked={chosen.includes(id)}
              onChange={({ target }) =>
                onChange(target.checked ? [...chosen, id] : chosen.filter((one) => one !== id))
              }
            />
            <span>{name}</span>
          </label>
        ))}
      </div>
      {error && <p className="field__error">{error}</p>}
    </fieldset>
  );
}

export function StaffDialog({ staff, onClose }: { staff?: Staff; onClose: () => void }) {
  const navigate = useNavigate();
  const { membership_id, branch_ids: ownBranches } = useMe();
  const roles = useRoles().filter(({ code }) => code !== 'ceo');
  const branches = useBranches();
  const [hasAccount, setHasAccount] = useState(false);
  const isSelf = staff?.id === membership_id;
  const isDirector = staff?.roles.some(({ id }) => !roles.some((role) => role.id === id));
  const form = useForm(
    {
      first_name: staff?.first_name ?? '',
      last_name: staff?.last_name ?? '',
      phone_number: staff?.phone_number ?? '',
      username: staff?.username ?? '',
      email: staff?.email ?? '',
      password: '',
      hired_on: staff?.hired_on ?? today(),
      role_ids: staff?.roles.map(({ id }) => id) ?? [],
      // Empty: every branch.
      branch_ids: staff?.branch_ids ?? [],
    },
    async ({ role_ids, branch_ids, hired_on, password, ...person }) => {
      const personal = { ...person, username: orNull(person.username), email: orNull(person.email) };
      const job = {
        role_ids,
        hired_on,
        branch_ids: branch_ids.length || ownBranches ? branch_ids : null,
      };
      if (staff) {
        const params = { path: { staff_id: staff.id } };
        const body = isSelf || isDirector ? personal : { ...personal, ...job };
        await send(api.PATCH('/staff/{staff_id}', { params, body }));
        toast(t('common.saved'));
        onClose();
        return;
      }
      const created = await send(
        hasAccount
          ? api.POST('/staff/existing', { body: { ...job, phone_number: person.phone_number } })
          : api.POST('/staff', { body: { ...personal, ...job, password } }),
      );
      toast(t('staff.added'));
      onClose();
      navigate(`/staff/${created.id}`);
    },
  );
  const { values } = form;
  return (
    <Dialog title={staff ? t('action.edit') : t('staff.new')} onClose={onClose}>
      {!staff && (
        <div>
          <Segments
            label={t('staff.how')}
            value={hasAccount ? 'old' : 'new'}
            options={[
              { value: 'new', label: t('staff.isNew') },
              { value: 'old', label: t('staff.existing') },
            ]}
            onChange={(next) => setHasAccount(next === 'old')}
          />
        </div>
      )}
      <FormBody
        form={form}
        action={staff ? t('action.save') : t('action.add')}
        onCancel={onClose}
      >
        {hasAccount ? (
          <PhoneField
            form={form}
            name="phone_number"
            label={t('common.phone')}
            hint={t('staff.existingHint')}
          />
        ) : (
          <>
            <div className="form-row">
              <TextField form={form} name="first_name" label={t('student.firstName')} />
              <TextField form={form} name="last_name" label={t('student.lastName')} />
            </div>
            <div className="form-row">
              <PhoneField form={form} name="phone_number" label={t('common.phone')} />
              <TextField
                form={form}
                name="username"
                label={t('staff.username')}
                hint={t('staff.usernameHint')}
                autoComplete="off"
                autoCapitalize="none"
                isOptional
              />
            </div>
            <div className="form-row">
              <TextField
                form={form}
                name="email"
                label={t('staff.email')}
                type="email"
                isOptional
              />
              {!staff && (
                <TextField
                  form={form}
                  name="password"
                  label={t('staff.password')}
                  hint={t('staff.passwordHint')}
                  autoComplete="off"
                  minLength={8}
                />
              )}
            </div>
          </>
        )}
        {!isSelf && !isDirector && (
          <>
            <Checks
              label={t('staff.roles')}
              options={roles}
              chosen={values.role_ids}
              error={form.wrong('role_ids')}
              onChange={(role_ids) => form.set({ role_ids })}
            />
            {branches.length > 1 && (
              <Checks
                label={t('staff.branches')}
                options={
                  ownBranches ? branches : [{ id: '', name: t('common.allBranches') }, ...branches]
                }
                chosen={values.branch_ids.length || ownBranches ? values.branch_ids : ['']}
                onChange={(chosen) =>
                  form.set({
                    branch_ids: chosen.at(-1) === '' ? [] : chosen.filter((id) => id !== ''),
                  })
                }
              />
            )}
            <div className="form-row">
              <TextField form={form} name="hired_on" label={t('staff.hiredOn')} type="date" />
            </div>
          </>
        )}
      </FormBody>
    </Dialog>
  );
}

export function ResetPasswordDialog({ staff, onClose }: { staff: Staff; onClose: () => void }) {
  const form = useForm({ password: '' }, async (body) => {
    await send(
      api.PUT('/staff/{staff_id}/password', { params: { path: { staff_id: staff.id } }, body }),
    );
    toast(t('staff.resetDone'));
    onClose();
  });
  return (
    <Dialog title={t('staff.reset')} onClose={onClose}>
      <p className="muted">{t('staff.resetText')}</p>
      <FormBody form={form} action={t('staff.reset')} onCancel={onClose}>
        <TextField
          form={form}
          name="password"
          label={t('account.newPassword')}
          hint={t('staff.passwordHint')}
          autoComplete="off"
          minLength={8}
          autoFocus
        />
      </FormBody>
    </Dialog>
  );
}
