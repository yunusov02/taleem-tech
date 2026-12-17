import { $api, api, type Schema } from '@/api/client';
import { ME, queryClient, send } from '@/api/query';
import { t } from '@/i18n';
import {
  CheckField,
  FormBody,
  MoneyField,
  orNull,
  PhoneField,
  plainNumber,
  SelectField,
  TextAreaField,
  TextField,
  useForm,
} from '@/ui/form';
import { toast } from '@/ui/overlays';
import { Load, Sheet } from '@/ui/page';
import { Swatches } from '@/ui/swatches';
import { DomainSheet } from './domain';
import { LogoForm } from './logo';

// The last days are not in every month.
const DAYS = Array.from({ length: 28 }, (_, index) => String(index + 1));

const FREEZE_AFTER = [1, 3, 5, 7, 10, 14, 20, 25];

export function CentreSettings() {
  const centre = $api.useQuery('get', '/centre');
  const rules = $api.useQuery('get', '/centre/settings');
  return (
    <>
      <Sheet title={t('settings.centre')}>
        <LogoForm />
        <Load query={centre}>{(data) => <CentreForm centre={data} />}</Load>
      </Sheet>
      <DomainSheet />
      <Sheet title={t('settings.rules')}>
        <Load query={rules}>{(data) => <RulesForm rules={data} />}</Load>
      </Sheet>
    </>
  );
}

function CentreForm({ centre }: { centre: Schema['CentreRead'] }) {
  const form = useForm(
    {
      name: centre.name,
      phone: centre.phone ?? '',
      description: centre.description ?? '',
      colour: centre.colour,
    },
    async ({ name, phone, description, colour }) => {
      await send(
        api.PATCH('/centre', {
          body: { name, phone: orNull(phone), description: orNull(description), colour },
        }),
      );
      await queryClient.invalidateQueries({ queryKey: ME }); // the menu shows the name
      toast(t('common.saved'));
    },
  );
  return (
    <FormBody form={form} action={t('action.save')}>
      <div className="form-row">
        <TextField
          form={form}
          name="name"
          label={t('settings.centreName')}
          minLength={2}
          maxLength={100}
        />
        <PhoneField form={form} name="phone" label={t('common.phone')} isOptional />
      </div>
      <TextAreaField
        form={form}
        name="description"
        label={t('settings.description')}
        rows={2}
        isOptional
      />
      <Swatches
        label={t('settings.colour')}
        hint={t('settings.colourHint')}
        value={form.values.colour}
        onChange={(colour) => form.set({ colour })}
      />
    </FormBody>
  );
}

function RulesForm({ rules }: { rules: Schema['SettingsRead'] }) {
  const form = useForm(
    {
      charge_absent_monthly: rules.charge_absent_monthly,
      charge_absent_per_lesson: rules.charge_absent_per_lesson,
      charge_excused: rules.charge_excused,
      require_cash_shift: rules.require_cash_shift,
      payment_due_day: String(rules.payment_due_day),
      freeze_debt_days: rules.freeze_debt_days ? String(rules.freeze_debt_days) : '',
      referral_bonus: plainNumber(rules.referral_bonus),
      referral_welcome: plainNumber(rules.referral_welcome),
      asks_home: rules.asks_home,
      uses_coins: rules.coins_per_lesson !== null,
      coins_per_lesson: String(rules.coins_per_lesson ?? 10),
    },
    async ({
      payment_due_day,
      freeze_debt_days,
      referral_bonus,
      referral_welcome,
      uses_coins,
      coins_per_lesson,
      ...body
    }) => {
      await send(
        api.PATCH('/centre/settings', {
          body: {
            ...body,
            payment_due_day: Number(payment_due_day),
            freeze_debt_days: freeze_debt_days ? Number(freeze_debt_days) : null,
            referral_bonus: referral_bonus || '0',
            referral_welcome: referral_welcome || '0',
            coins_per_lesson: uses_coins ? Number(coins_per_lesson) : null,
          },
        }),
      );
      await queryClient.invalidateQueries({ queryKey: ME }); // the shop in the menu
      toast(t('common.saved'));
    },
  );
  return (
    <FormBody form={form} action={t('action.save')}>
      <SelectField
        form={form}
        name="payment_due_day"
        label={t('settings.dueDay')}
        hint={t('settings.dueDayHint')}
        options={DAYS.map((day) => ({ value: day, label: t('settings.dayOfMonth', { day }) }))}
      />
      <SelectField
        form={form}
        name="freeze_debt_days"
        label={t('settings.freezeDebt')}
        hint={t('settings.freezeDebtHint')}
        empty={t('settings.freezeNever')}
        options={FREEZE_AFTER.map((days) => ({
          value: String(days),
          label: t('settings.freezeAfter', { count: days }),
        }))}
      />
      <div className="form-row">
        <MoneyField
          form={form}
          name="referral_bonus"
          label={t('settings.referralBonus')}
          hint={t('settings.referralHint')}
          isOptional
        />
        <MoneyField
          form={form}
          name="referral_welcome"
          label={t('settings.referralWelcome')}
          hint={t('settings.referralWelcomeHint')}
          isOptional
        />
      </div>
      <CheckField
        form={form}
        name="uses_coins"
        label={t('settings.usesCoins')}
        hint={t('settings.usesCoinsHint')}
      />
      {form.values.uses_coins && (
        <TextField
          form={form}
          name="coins_per_lesson"
          label={t('settings.coinsPerLesson')}
          hint={t('settings.coinsPerLessonHint')}
          inputMode="numeric"
        />
      )}
      <CheckField
        form={form}
        name="asks_home"
        label={t('settings.asksHome')}
        hint={t('settings.asksHomeHint')}
      />
      <CheckField form={form} name="charge_absent_monthly" label={t('settings.absentMonthly')} />
      <CheckField
        form={form}
        name="charge_absent_per_lesson"
        label={t('settings.absentPerLesson')}
      />
      <CheckField form={form} name="charge_excused" label={t('settings.excused')} />
      <CheckField
        form={form}
        name="require_cash_shift"
        label={t('settings.cashShift')}
        hint={t('settings.cashShiftHint')}
      />
      <p className="muted">{t('settings.rulesHint')}</p>
    </FormBody>
  );
}
