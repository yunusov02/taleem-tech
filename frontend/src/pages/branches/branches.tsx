import { Pencil, Plus, QrCode, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { $api, api, type Schema } from '@/api/client';
import { useColleagues, useRooms } from '@/api/lists';
import { useCan } from '@/api/me';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { Button } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import { FormBody, orNull, SelectField, TextField, toOptions, useForm } from '@/ui/form';
import { Menu, type MenuAction } from '@/ui/menu';
import { ask, toast, useAction } from '@/ui/overlays';
import { Empty, Load, Page, Sheet } from '@/ui/page';
import { parsePlace, placeOf, placeText } from '@/ui/place';
import { PlaceField } from '@/ui/place-field';
import { DoorDialog } from './door';

type Branch = Schema['BranchRead'];
type Room = Schema['RoomRead'];
type Opened =
  | { what: 'branch'; branch?: Branch }
  | { what: 'door'; branch: Branch }
  | { what: 'room'; branchId: string; room?: Room };

export function BranchesPage() {
  const can = useCan();
  const { run } = useAction();
  const rooms = useRooms();
  const colleagues = useColleagues();
  const [opened, setOpened] = useState<Opened | null>(null);
  const close = () => setOpened(null);
  const query = $api.useQuery('get', '/branches', { params: { query: { limit: 100 } } });

  async function remove(name: string, request: () => Promise<unknown>) {
    const isSure = await ask({
      title: t('common.deleteSure', { name }),
      action: t('action.delete'),
      isDangerous: true,
    });
    if (isSure) await run(request, t('common.deleted'));
  }

  const branchActions = (branch: Branch): MenuAction[] => [
    {
      label: t('action.edit'),
      icon: Pencil,
      onSelect: () => setOpened({ what: 'branch', branch }),
    },
    {
      label: t('door.title'),
      icon: QrCode,
      onSelect: () => setOpened({ what: 'door', branch }),
    },
    {
      label: t('action.delete'),
      icon: Trash2,
      isDangerous: true,
      onSelect: () =>
        remove(branch.name, () =>
          send(api.DELETE('/branches/{branch_id}', { params: { path: { branch_id: branch.id } } })),
        ),
    },
  ];
  const roomActions = (room: Room): MenuAction[] => [
    {
      label: t('action.edit'),
      icon: Pencil,
      onSelect: () => setOpened({ what: 'room', branchId: room.branch.id, room }),
    },
    {
      label: t('action.delete'),
      icon: Trash2,
      isDangerous: true,
      onSelect: () =>
        remove(room.name, () =>
          send(api.DELETE('/rooms/{room_id}', { params: { path: { room_id: room.id } } })),
        ),
    },
  ];

  return (
    <Page
      title={t('menu.branches')}
      actions={
        can('branches.manage') && (
          <Button variant="primary" icon={Plus} onClick={() => setOpened({ what: 'branch' })}>
            {t('branch.new')}
          </Button>
        )
      }
    >
      <Load query={query}>
        {({ items }) =>
          items.length ? (
            items.map((branch) => {
              const here = rooms.filter((room) => room.branch.id === branch.id);
              const manager = colleagues.find(({ id }) => id === branch.manager_id);
              return (
                <Sheet
                  key={branch.id}
                  title={branch.name}
                  actions={
                    <>
                      {can('rooms.manage') && (
                        <Button
                          size="small"
                          icon={Plus}
                          onClick={() => setOpened({ what: 'room', branchId: branch.id })}
                        >
                          {t('room.new')}
                        </Button>
                      )}
                      {can('branches.manage') && (
                        <Menu label={t('action.manage')} actions={branchActions(branch)} />
                      )}
                    </>
                  }
                >
                  {(branch.location || manager) && (
                    <p className="muted">
                      {[branch.location, manager && `${t('branch.manager')}: ${manager.name}`]
                        .filter(Boolean)
                        .join('. ')}
                    </p>
                  )}
                  {here.length ? (
                    <ul className="rooms">
                      {here.map((room) => (
                        <li key={room.id}>
                          <span>
                            <strong>{room.name}</strong>
                            {room.capacity && (
                              <small>{t('room.places', { count: room.capacity })}</small>
                            )}
                          </span>
                          {can('rooms.manage') && (
                            <Menu label={t('action.manage')} actions={roomActions(room)} />
                          )}
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="muted">{t('branch.noRooms')}</p>
                  )}
                </Sheet>
              );
            })
          ) : (
            <Empty text={t('branch.empty')} />
          )
        }
      </Load>
      {opened?.what === 'branch' && <BranchDialog branch={opened.branch} onClose={close} />}
      {opened?.what === 'door' && <DoorDialog branch={opened.branch} onClose={close} />}
      {opened?.what === 'room' && (
        <RoomDialog branchId={opened.branchId} room={opened.room} onClose={close} />
      )}
    </Page>
  );
}

function BranchDialog({ branch, onClose }: { branch?: Branch; onClose: () => void }) {
  const colleagues = useColleagues();
  const here = branch ? placeOf(branch) : null;
  const form = useForm(
    {
      name: branch?.name ?? '',
      location: branch?.location ?? '',
      manager_id: branch?.manager_id ?? '',
      place: here ? placeText(here) : '',
    },
    async ({ name, location, manager_id, place }) => {
      const point = parsePlace(place);
      if (place.trim() && !point) throw new Error(t('place.wrong'));
      const body = {
        name,
        location: orNull(location),
        manager_id: orNull(manager_id),
        latitude: point?.latitude ?? null,
        longitude: point?.longitude ?? null,
      };
      await send(
        branch
          ? api.PATCH('/branches/{branch_id}', {
              params: { path: { branch_id: branch.id } },
              body,
            })
          : api.POST('/branches', { body }),
      );
      toast(branch ? t('common.saved') : t('common.added'));
      onClose();
    },
  );
  return (
    <Dialog title={branch ? t('action.edit') : t('branch.new')} onClose={onClose}>
      <FormBody
        form={form}
        action={branch ? t('action.save') : t('action.add')}
        onCancel={onClose}
      >
        <TextField
          form={form}
          name="name"
          label={t('branch.name')}
          minLength={2}
          maxLength={50}
          autoFocus
        />
        <TextField form={form} name="location" label={t('branch.location')} isOptional />
        <SelectField
          form={form}
          name="manager_id"
          label={t('branch.manager')}
          options={toOptions(colleagues)}
          empty={t('branch.noManager')}
        />
        <PlaceField form={form} name="place" label={t('branch.place')} isOptional />
      </FormBody>
    </Dialog>
  );
}

function RoomDialog({
  branchId,
  room,
  onClose,
}: {
  branchId: string;
  room?: Room;
  onClose: () => void;
}) {
  const form = useForm(
    { name: room?.name ?? '', capacity: String(room?.capacity ?? '') },
    async ({ name, capacity }) => {
      const body = { name, capacity: capacity ? Number(capacity) : null };
      await send(
        room
          ? api.PATCH('/rooms/{room_id}', { params: { path: { room_id: room.id } }, body })
          : api.POST('/rooms', { body: { ...body, branch_id: branchId } }),
      );
      toast(room ? t('common.saved') : t('common.added'));
      onClose();
    },
  );
  return (
    <Dialog title={room ? t('action.edit') : t('room.new')} onClose={onClose}>
      <FormBody
        form={form}
        action={room ? t('action.save') : t('action.add')}
        onCancel={onClose}
      >
        <div className="form-row">
          <TextField form={form} name="name" label={t('room.name')} maxLength={50} autoFocus />
          <TextField
            form={form}
            name="capacity"
            label={t('room.capacity')}
            type="number"
            min={1}
            isOptional
          />
        </div>
      </FormBody>
    </Dialog>
  );
}
