import { useState } from 'react';
import { Link } from 'react-router';
import { $api, api, type Schema } from '@/api/client';
import { useOpenGroups } from '@/api/lists';
import { useCan } from '@/api/me';
import { hasCode } from '@/api/problem';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { addDays, formatDate, formatMoney, formatNumber, today } from '@/i18n/format';
import { Button } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import {
  CheckField,
  ChoiceField,
  FormBody,
  MoneyField,
  orNull,
  plainNumber,
  SelectField,
  TextField,
  toOptions,
  useForm,
} from '@/ui/form';
import { Menu, type MenuAction } from '@/ui/menu';
import { ask, toast, useAction } from '@/ui/overlays';
import { Chip } from '@/ui/page';
import { paperUrl } from '@/ui/paper';
import { Picker, type Found } from '@/ui/picker';
import { useStudentSearch } from '@/pages/students/search';

type Enrollment = Schema['EnrollmentRead'];
type Opened = 'price' | 'discount' | 'promo' | 'freeze' | 'transfer' | 'leave';

const TONE = {
  active: 'good',
  frozen: 'warn',
  completed: 'info',
  transferred: 'off',
  left: 'off',
} as const;

/** Places in groups: of one student, or of one group. */
export function EnrollmentList({
  items,
  shows,
}: {
  items: Enrollment[];
  shows: 'group' | 'student';
}) {
  const canOpen = useCan()(shows === 'group' ? 'groups.read' : 'students.read');
  return (
    <ul className="places">
      {items.map((place) => {
        const about = place[shows];
        const { joined_on: from, left_on: to } = place;
        return (
          <li key={place.id} data-over={to !== null || undefined}>
            <div className="places__text">
              <span>
                {canOpen ? (
                  <Link to={`/${shows}s/${about.id}`}>{about.name}</Link>
                ) : (
                  <strong>{about.name}</strong>
                )}
                {(place.status !== 'active' || shows === 'group') && (
                  <Chip tone={TONE[place.status]}>{t(`enrollmentStatus.${place.status}`)}</Chip>
                )}
              </span>
              <small>
                {to
                  ? t('enroll.periodTo', { from: formatDate(from), to: formatDate(to) })
                  : t('enroll.period', { from: formatDate(from) })}
                {place.price !== null && `, ${t('enroll.price')}: ${formatMoney(place.price)}`}
                {place.left_reason && `, ${t(`leftReason.${place.left_reason}`)}`}
              </small>
              {place.left_comment && <small>{place.left_comment}</small>}
              {place.freeze && to === null && <small>{describeFreeze(place.freeze)}</small>}
              <Discounts place={place} />
            </div>
            <Actions place={place} />
          </li>
        );
      })}
    </ul>
  );
}

function describeFreeze({ reason, starts_on, ends_on, comment }: Schema['FreezeRead']): string {
  if (reason === 'debt') return t('enroll.frozenDebt', { from: formatDate(starts_on) });
  const days = ends_on
    ? t('enroll.frozenDays', { from: formatDate(starts_on), to: formatDate(ends_on) })
    : t('enroll.frozenSince', { from: formatDate(starts_on) });
  return comment ? `${days}, ${comment}` : days;
}

function Discounts({ place }: { place: Enrollment }) {
  const canChange = useCan()('prices.manage');
  const { run, isBusy } = useAction();

  async function remove({ id, valid_from }: Schema['DiscountRead']) {
    const isSure = await ask({
      title: t('enroll.discountRemoveSure', { name: place.student.name }),
      action: t('enroll.discountRemove'),
    });
    if (!isSure) return;
    const params = { path: { discount_id: id } };
    await run(
      () =>
        // Lessons before today keep their discount. One that starts today was a mistake.
        send(
          valid_from < today()
            ? api.PATCH('/discounts/{discount_id}', {
                params,
                body: { valid_to: addDays(today(), -1) },
              })
            : api.DELETE('/discounts/{discount_id}', { params }),
        ),
      t('enroll.discountRemoved'),
    );
  }

  return place.discounts
    .filter(({ valid_to }) => !valid_to || valid_to >= today())
    .map((discount) => (
      <small key={discount.id} className="places__discount">
        {t('ledger.discount')}{' '}
        {discount.kind === 'percent'
          ? `${formatNumber(discount.value)}%`
          : formatMoney(discount.value)}
        {discount.valid_to &&
          `, ${t('enroll.discountUntilDay', { day: formatDate(discount.valid_to) })}`}
        {discount.reason && `, ${discount.reason}`}
        {canChange && (
          <button
            type="button"
            className="link"
            disabled={isBusy}
            onClick={() => remove(discount)}
          >
            {t('enroll.discountRemove')}
          </button>
        )}
      </small>
    ));
}

function Actions({ place }: { place: Enrollment }) {
  const can = useCan();
  const { run } = useAction();
  const [opened, setOpened] = useState<Opened | null>(null);
  if (place.status !== 'active' && place.status !== 'frozen') return null;
  const params = { path: { enrollment_id: place.id } };
  const close = () => setOpened(null);

  const unfreeze = () =>
    run(
      () => send(api.POST('/enrollments/{enrollment_id}/unfreeze', { params })),
      t('enroll.unfrozen'),
    );

  const actions: MenuAction[] = [];
  if (can('prices.manage'))
    actions.push(
      { label: t('enroll.setPrice'), onSelect: () => setOpened('price') },
      { label: t('enroll.discount'), onSelect: () => setOpened('discount') },
    );
  if (can('students.manage') && place.left_on === null)
    actions.push({
      label: t('contract.make'),
      onSelect: async () => {
        await run(async () => {
          const { id, number } = await send(
            api.POST('/contracts/{enrollment_id}', { params }),
          );
          toast(t('contract.made', { number }), false, {
            href: paperUrl(`/contracts/${id}/file`),
            label: t('contract.open'),
          });
        });
      },
    });
  if (can('groups.manage'))
    actions.push(
      { label: t('enroll.promo'), onSelect: () => setOpened('promo') },
      place.freeze
        ? { label: t('enroll.unfreeze'), onSelect: unfreeze }
        : { label: t('enroll.freeze'), onSelect: () => setOpened('freeze') },
      { label: t('enroll.transfer'), onSelect: () => setOpened('transfer') },
      { label: t('enroll.leave'), onSelect: () => setOpened('leave'), isDangerous: true },
      {
        label: t('enroll.delete'),
        isDangerous: true,
        onSelect: async () => {
          const isSure = await ask({
            title: t('common.deleteSure', { name: `${place.student.name}, ${place.group.name}` }),
            action: t('action.delete'),
            isDangerous: true,
          });
          if (isSure)
            run(
              () => send(api.DELETE('/enrollments/{enrollment_id}', { params })),
              t('common.deleted'),
            );
        },
      },
    );
  return (
    <>
      <Menu label={t('action.manage')} actions={actions} />
      {opened === 'price' && <PriceDialog place={place} onClose={close} />}
      {opened === 'discount' && <DiscountDialog place={place} onClose={close} />}
      {opened === 'promo' && <PromoDialog place={place} onClose={close} />}
      {opened === 'freeze' && <FreezeDialog place={place} onClose={close} />}
      {opened === 'transfer' && <TransferDialog place={place} onClose={close} />}
      {opened === 'leave' && <LeaveDialog place={place} onClose={close} />}
    </>
  );
}

// --- dialogs --------------------------------------------------------------

type DialogProps = { place: Enrollment; onClose: () => void };

function PriceDialog({ place, onClose }: DialogProps) {
  const form = useForm({ price: plainNumber(place.price) }, async ({ price }) => {
    await send(
      api.PATCH('/enrollments/{enrollment_id}', {
        params: { path: { enrollment_id: place.id } },
        body: { price: orNull(price) },
      }),
    );
    toast(t('common.saved'));
    onClose();
  });
  return (
    <Dialog title={t('enroll.setPrice')} onClose={onClose}>
      <FormBody form={form} action={t('action.save')} onCancel={onClose}>
        <MoneyField
          form={form}
          name="price"
          label={t('enroll.price')}
          hint={t('enroll.priceHint')}
          isOptional
          autoFocus
        />
      </FormBody>
    </Dialog>
  );
}

function DiscountDialog({ place, onClose }: DialogProps) {
  const usual = $api.useQuery('get', '/centre/settings').data?.default_discount_kind;
  const form = useForm(
    { kind: '' as Schema['DiscountKind'] | '', value: '', valid_from: today(), valid_to: '', reason: '' },
    async ({ kind, value, valid_from, valid_to, reason }) => {
      await send(
        api.POST('/enrollments/{enrollment_id}/discounts', {
          params: { path: { enrollment_id: place.id } },
          body: {
            kind: kind || usual || 'percent',
            value,
            valid_from,
            valid_to: orNull(valid_to),
            reason: orNull(reason),
          },
        }),
      );
      toast(t('enroll.discountDone'));
      onClose();
    },
  );
  const shown = { ...form, values: { ...form.values, kind: form.values.kind || usual || 'percent' } };
  return (
    <Dialog title={t('enroll.discount')} onClose={onClose}>
      <FormBody form={form} action={t('enroll.discount')} onCancel={onClose}>
        <ChoiceField
          form={shown as typeof form}
          name="kind"
          label={t('ledger.discount')}
          options={(['percent', 'amount'] as const).map((value) => ({
            value,
            label: t(`discountKind.${value}`),
          }))}
        />
        <MoneyField form={form} name="value" label={t('enroll.discountValue')} />
        <div className="form-row">
          <TextField form={form} name="valid_from" label={t('enroll.since')} type="date" />
          <TextField
            form={form}
            name="valid_to"
            label={t('enroll.discountUntil')}
            hint={t('enroll.discountForever')}
            type="date"
            isOptional
          />
        </div>
        <TextField form={form} name="reason" label={t('enroll.discountReason')} isOptional />
      </FormBody>
    </Dialog>
  );
}

function PromoDialog({ place, onClose }: DialogProps) {
  const form = useForm({ code: '' }, async (body) => {
    await send(
      api.POST('/enrollments/{enrollment_id}/promo-code', {
        params: { path: { enrollment_id: place.id } },
        body,
      }),
    );
    toast(t('enroll.discountDone'));
    onClose();
  });
  return (
    <Dialog title={t('enroll.promo')} onClose={onClose}>
      <FormBody form={form} action={t('enroll.promo')} onCancel={onClose}>
        <TextField
          form={form}
          name="code"
          label={t('rule.code')}
          maxLength={30}
          autoCapitalize="characters"
          autoFocus
        />
      </FormBody>
    </Dialog>
  );
}

function FreezeDialog({ place, onClose }: DialogProps) {
  const form = useForm(
    { starts_on: today(), ends_on: '', comment: '' },
    async ({ starts_on, ends_on, comment }) => {
      await send(
        api.POST('/enrollments/{enrollment_id}/freeze', {
          params: { path: { enrollment_id: place.id } },
          body: { starts_on, ends_on: orNull(ends_on), comment: orNull(comment) },
        }),
      );
      toast(t('enroll.frozen'));
      onClose();
    },
  );
  return (
    <Dialog title={t('enroll.freeze')} onClose={onClose}>
      <p className="muted">{t('enroll.freezeText')}</p>
      <FormBody form={form} action={t('enroll.freeze')} onCancel={onClose}>
        <div className="form-row">
          <TextField form={form} name="starts_on" label={t('enroll.since')} type="date" />
          <TextField
            form={form}
            name="ends_on"
            label={t('enroll.lastDay')}
            hint={t('enroll.freezeForever')}
            type="date"
            min={form.values.starts_on}
            isOptional
          />
        </div>
        <TextField form={form} name="comment" label={t('common.note')} isOptional />
      </FormBody>
    </Dialog>
  );
}

function TransferDialog({ place, onClose }: DialogProps) {
  const groups = useOpenGroups().filter(({ id }) => id !== place.group.id);
  const form = useForm({ group_id: '', since: today(), comment: '' }, async (values) => {
    await send(
      api.POST('/enrollments/{enrollment_id}/transfer', {
        params: { path: { enrollment_id: place.id } },
        body: { ...values, comment: orNull(values.comment) },
      }),
    );
    toast(t('enroll.transferred'));
    onClose();
  });
  return (
    <Dialog title={t('enroll.transfer')} onClose={onClose}>
      <FormBody form={form} action={t('enroll.transfer')} onCancel={onClose}>
        <SelectField
          form={form}
          name="group_id"
          label={t('enroll.toGroup')}
          options={toOptions(groups)}
        />
        <TextField form={form} name="since" label={t('enroll.since')} type="date" />
        <TextField form={form} name="comment" label={t('common.note')} isOptional />
      </FormBody>
    </Dialog>
  );
}

const LEFT: Schema['LeftReason'][] = [
  'moved_to_another_center',
  'personal_reasons',
  'financial_issues',
  'lack_of_time',
  'low_attendance',
  'low_motivation',
  'health_issues',
  'did_not_like_teacher',
  'did_not_like_group',
  'unknown',
];

function LeaveDialog({ place, onClose }: DialogProps) {
  const form = useForm(
    { left_on: today(), reason: '', comment: '', completed: false },
    async ({ left_on, reason, comment, completed }) => {
      await send(
        api.POST('/enrollments/{enrollment_id}/leave', {
          params: { path: { enrollment_id: place.id } },
          body: {
            left_on,
            completed,
            reason: (reason || 'unknown') as Schema['LeftReason'],
            comment: orNull(comment),
          },
        }),
      );
      toast(t('enroll.left'));
      onClose();
    },
  );
  return (
    <Dialog title={t('enroll.leave')} onClose={onClose}>
      <FormBody form={form} action={t('enroll.leave')} isDangerous onCancel={onClose}>
        <TextField form={form} name="left_on" label={t('enroll.lastDay')} type="date" />
        <CheckField form={form} name="completed" label={t('enroll.finished')} />
        {!form.values.completed && (
          <SelectField
            form={form}
            name="reason"
            label={t('enroll.leftReason')}
            options={LEFT.map((value) => ({ value, label: t(`leftReason.${value}`) }))}
          />
        )}
        <TextField form={form} name="comment" label={t('common.note')} isOptional />
      </FormBody>
    </Dialog>
  );
}

/** One side is known: the student or the group. The other one is chosen. */
export function EnrollDialog({
  student,
  group,
  onClose,
}: {
  student?: Schema['StudentDetail'];
  group?: Schema['GroupDetail'];
  onClose: () => void;
}) {
  const can = useCan();
  const { run, isBusy } = useAction();
  const groups = useOpenGroups(student?.branch.id, !group);
  const [chosen, setChosen] = useState<Found | null>(null);
  const [isFull, setFull] = useState(false);
  const student_id = student?.id ?? chosen?.id ?? '';
  const form = useForm(
    { group_id: group?.id ?? '', joined_on: today(), price: '', promo_code: '' },
    async (values) => {
      setFull(false);
      try {
        await send(
          api.POST('/enrollments', {
            body: {
              ...values,
              student_id,
              price: orNull(values.price) ?? undefined,
              promo_code: orNull(values.promo_code),
            },
          }),
        );
      } catch (error) {
        setFull(hasCode(error, 'group_full'));
        throw error;
      }
      toast(t('enroll.added'));
      onClose();
    },
  );
  return (
    <Dialog title={t('enroll.add')} onClose={onClose}>
      {group && (
        <Picker
          label={t('enroll.student')}
          chosen={chosen}
          onChoose={setChosen}
          useSearch={useStudentSearch}
          autoFocus
        />
      )}
      {student_id && (
        <FormBody form={form} action={t('enroll.add')} onCancel={onClose}>
          {!group && (
            <SelectField
              form={form}
              name="group_id"
              label={t('enroll.group')}
              options={groups.map(({ id, name, teacher }) => ({
                value: id,
                label: teacher ? `${name} (${teacher.name})` : name,
              }))}
            />
          )}
          <TextField form={form} name="joined_on" label={t('enroll.since')} type="date" />
          <TextField
            form={form}
            name="promo_code"
            label={t('rule.code')}
            maxLength={30}
            autoCapitalize="characters"
            isOptional
          />
          {can('prices.manage') && (
            <MoneyField
              form={form}
              name="price"
              label={t('enroll.price')}
              hint={t('enroll.priceHint')}
              isOptional
            />
          )}
          {isFull && (
            <div>
              <Button
                isBusy={isBusy}
                onClick={async () => {
                  const { group_id } = form.values;
                  const isDone = await run(
                    () => send(api.POST('/waitlist', { body: { student_id, group_id } })),
                    t('enroll.waiting'),
                  );
                  if (isDone) onClose();
                }}
              >
                {t('enroll.waitlist')}
              </Button>
            </div>
          )}
        </FormBody>
      )}
    </Dialog>
  );
}
