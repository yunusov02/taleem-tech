import { MapPin } from 'lucide-react';
import { useState } from 'react';
import { $api, api, type Schema } from '@/api/client';
import { useBranches } from '@/api/lists';
import { useCan } from '@/api/me';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { formatDate } from '@/i18n/format';
import { Button } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import { CheckField, FormBody, SelectField, useForm } from '@/ui/form';
import { ask, toast, useAction } from '@/ui/overlays';
import { Facts, Load, Sheet } from '@/ui/page';
import { PlaceField, PlaceMap } from '@/ui/place-field';
import { parsePlace, placeOf, placeText } from '@/ui/place';

type Student = Schema['StudentDetail'];
type Home = Schema['StudentHomeRead'];
const THEMSELVES = 'student';

/** On the card of a student: is there a point on the map, and who has agreed to it. */
export function StudentHome({ student }: { student: Student }) {
  const can = useCan();
  const isFor = can('students.manage') || can('locations.read');
  const query = $api.useQuery(
    'get',
    '/students/{student_id}/home',
    { params: { path: { student_id: student.id } } },
    { enabled: isFor },
  );
  if (!isFor) return null;
  return (
    <Sheet title={t('home.title')}>
      <Load query={query}>{(found) => <Found student={student} found={found} />}</Load>
    </Sheet>
  );
}

function Found({ student, found: { home, needs_parent } }: { student: Student; found: Home }) {
  const canManage = useCan()('students.manage');
  const branch = useBranches().find(({ id }) => id === student.branch.id);
  const { run } = useAction();
  const [opened, setOpened] = useState<'map' | 'edit' | null>(null);
  const close = () => setOpened(null);
  const place = home && placeOf(home);
  const isAgreed = home !== null && home.withdrawn_at === null;
  const sign = branch && placeOf(branch);

  async function forget() {
    const isSure = await ask({
      title: t('home.forgetSure'),
      text: t('home.forgetText'),
      action: t('home.forget'),
      isDangerous: true,
    });
    const params = { path: { student_id: student.id } };
    if (isSure)
      await run(
        () => send(api.DELETE('/students/{student_id}/home', { params })),
        t('home.forgotten'),
      );
  }

  return (
    <div className="home-sheet">
      {isAgreed ? (
        <Facts
          rows={[
            [t('home.agreedBy'), `${home.agreed_by} (${t(`agreedAs.${home.agreed_as}`)})`],
            [t('home.agreedAt'), formatDate(home.agreed_at)],
            [t('home.writtenBy'), home.created_by?.name ?? t('home.fromTelegram')],
          ]}
        />
      ) : (
        <p className="muted">
          {home?.withdrawn_at
            ? t('home.withdrawn', { day: formatDate(home.withdrawn_at) })
            : t('home.none')}
        </p>
      )}
      <div className="form-actions">
        {place && (
          <Button size="small" icon={MapPin} onClick={() => setOpened('map')}>
            {t('home.show')}
          </Button>
        )}
        {canManage && (
          <Button size="small" onClick={() => setOpened('edit')}>
            {isAgreed ? t('home.change') : t('home.set')}
          </Button>
        )}
        {canManage && isAgreed && (
          <Button size="small" onClick={forget}>
            {t('home.forget')}
          </Button>
        )}
      </div>
      {opened === 'map' && place && (
        <Dialog title={`${student.first_name} ${student.last_name}`} onClose={close} isWide>
          <PlaceMap
            place={place}
            branch={branch && sign ? { ...sign, id: branch.id, name: branch.name } : undefined}
          />
        </Dialog>
      )}
      {opened === 'edit' && (
        <HomeDialog
          student={student}
          needsParent={needs_parent}
          place={place}
          around={sign ?? null}
          onClose={close}
        />
      )}
    </div>
  );
}

function HomeDialog({
  student,
  needsParent,
  place,
  around,
  onClose,
}: {
  student: Student;
  needsParent: boolean;
  place: ReturnType<typeof placeOf>;
  around: ReturnType<typeof placeOf>;
  onClose: () => void;
}) {
  const people = [
    ...(needsParent
      ? []
      : [{ value: THEMSELVES, label: `${student.first_name} ${student.last_name}` }]),
    ...(student.guardians ?? []).map((row) => ({ value: row.id, label: row.full_name })),
  ];
  const form = useForm(
    {
      who: people[0]?.value ?? '',
      place: place ? placeText(place) : '',
      has_agreed: false,
    },
    async ({ who, place: typed }) => {
      const chosen = parsePlace(typed);
      if (!chosen) throw new Error(t('place.wrong'));
      await send(
        api.PUT('/students/{student_id}/home', {
          params: { path: { student_id: student.id } },
          body: { ...chosen, has_agreed: true, guardian_id: who === THEMSELVES ? null : who },
        }),
      );
      toast(t('common.saved'));
      onClose();
    },
  );
  return (
    <Dialog title={t('home.title')} onClose={onClose}>
      {people.length ? (
        <FormBody form={form} action={t('action.save')} onCancel={onClose}>
          <SelectField
            form={form}
            name="who"
            label={t('home.agreedBy')}
            hint={needsParent ? t('home.childHint') : undefined}
            options={people}
          />
          <PlaceField form={form} name="place" label={t('place.label')} around={around} />
          <CheckField
            form={form}
            name="has_agreed"
            label={t('home.hasAgreed')}
            hint={t('home.hasAgreedHint')}
            isRequired
          />
        </FormBody>
      ) : (
        <p>{t('home.addParent')}</p>
      )}
    </Dialog>
  );
}
