import { Pencil, Plus, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { $api, api, type Schema } from '@/api/client';
import { useCan, type Permission } from '@/api/me';
import { ME, queryClient, send } from '@/api/query';
import { t } from '@/i18n';
import { Button } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import { CheckField, Checks, FormBody, TextField, useForm } from '@/ui/form';
import { Menu, type MenuAction } from '@/ui/menu';
import { ask, toast, useAction } from '@/ui/overlays';
import { Load, Sheet } from '@/ui/page';

type Role = Schema['RoleRead'];

const GROUPS = {
  centre: [
    'settings.manage',
    'roles.manage',
    'branches.manage',
    'rooms.manage',
    'courses.manage',
    'audit.read',
  ],
  staff: ['staff.read', 'staff.manage', 'accounts.manage'],
  study: [
    'students.read',
    'students.manage',
    'locations.read',
    'groups.read',
    'groups.manage',
    'attendance.mark',
  ],
  money: [
    'payments.read',
    'payments.create',
    'payments.cancel',
    'prices.manage',
    'finance.read',
    'finance.manage',
    'payroll.read',
    'payroll.manage',
  ],
  leads: ['leads.read', 'leads.manage', 'calls.read', 'calls.listen', 'site.manage'],
  assistant: ['assistant.use'],
} as const satisfies Record<string, Permission[]>;

// A permission that is in no group could not be given: then this line does not compile.
type Listed = (typeof GROUPS)[keyof typeof GROUPS][number];
const NAMES = Object.keys(GROUPS) as (keyof typeof GROUPS)[] satisfies Permission extends Listed
  ? unknown
  : never;

export function RoleSettings() {
  const { run } = useAction();
  const [opened, setOpened] = useState<Role | 'new' | null>(null);
  const query = $api.useQuery('get', '/roles');

  async function remove({ id, name }: Role) {
    const isSure = await ask({
      title: t('common.deleteSure', { name }),
      action: t('action.delete'),
      isDangerous: true,
    });
    if (!isSure) return;
    const params = { path: { role_id: id } };
    await run(() => send(api.DELETE('/roles/{role_id}', { params })), t('common.deleted'));
  }

  function actionsOf(role: Role): MenuAction[] {
    const actions: MenuAction[] = [
      { label: t('action.edit'), icon: Pencil, onSelect: () => setOpened(role) },
    ];
    if (role.code === null)
      actions.push({
        label: t('action.delete'),
        icon: Trash2,
        isDangerous: true,
        onSelect: () => remove(role),
      });
    return actions;
  }

  return (
    <Sheet
      title={t('settings.roles')}
      actions={
        <Button size="small" icon={Plus} onClick={() => setOpened('new')}>
          {t('role.new')}
        </Button>
      }
    >
      <Load query={query}>
        {(roles) => (
          <ul className="rows">
            {roles.map((role) => (
              <li key={role.id}>
                <span>
                  <strong>{role.name}</strong>
                  <small>
                    {role.code === 'ceo'
                      ? t('role.all')
                      : [
                          t('role.count', { count: role.permissions.length }),
                          role.own_groups_only && t('role.ownGroups'),
                        ]
                          .filter(Boolean)
                          .join('. ')}
                  </small>
                </span>
                {role.code !== 'ceo' && (
                  <Menu label={t('action.manage')} actions={actionsOf(role)} />
                )}
              </li>
            ))}
          </ul>
        )}
      </Load>
      {opened && (
        <RoleDialog
          role={opened === 'new' ? undefined : opened}
          onClose={() => setOpened(null)}
        />
      )}
    </Sheet>
  );
}

function RoleDialog({ role, onClose }: { role?: Role; onClose: () => void }) {
  const can = useCan();
  const form = useForm(
    {
      name: role?.name ?? '',
      own_groups_only: role?.own_groups_only ?? false,
      permissions: role?.permissions ?? [],
    },
    async (values) => {
      const body = { ...values, permissions: values.permissions as Permission[] };
      await send(
        role
          ? api.PATCH('/roles/{role_id}', { params: { path: { role_id: role.id } }, body })
          : api.POST('/roles', { body }),
      );
      await queryClient.invalidateQueries({ queryKey: ME }); // it may be one's own role
      toast(role ? t('common.saved') : t('common.added'));
      onClose();
    },
  );
  return (
    <Dialog title={role ? t('action.edit') : t('role.new')} isWide onClose={onClose}>
      <FormBody
        form={form}
        action={role ? t('action.save') : t('action.add')}
        onCancel={onClose}
      >
        <TextField
          form={form}
          name="name"
          label={t('role.name')}
          minLength={2}
          maxLength={50}
          autoFocus={!role}
        />
        <CheckField form={form} name="own_groups_only" label={t('role.ownGroups')} />
        {NAMES.map((group) => (
          <Checks
            key={group}
            label={t(`role.group.${group}`)}
            options={GROUPS[group].map((id) => ({
              id,
              name: t(`permission.${id}`),
              isDisabled: !can(id),
            }))}
            chosen={form.values.permissions}
            onChange={(permissions) => form.set({ permissions })}
          />
        ))}
      </FormBody>
    </Dialog>
  );
}
