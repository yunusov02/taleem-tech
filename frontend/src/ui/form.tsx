import { useId, useState, type FormEvent, type InputHTMLAttributes, type ReactNode } from 'react';
import { fieldProblems, problem } from '@/api/problem';
import { t } from '@/i18n';
import { Button } from './button';

export type Text<Values extends object> = {
  [Name in keyof Values]: Values[Name] extends string ? Name : never;
}[keyof Values] &
  string;
type Flag<Values extends object> = {
  [Name in keyof Values]: Values[Name] extends boolean ? Name : never;
}[keyof Values] &
  string;

export type Form<Values extends object> = ReturnType<typeof useForm<Values>>;

/** Keeps what is typed, sends it once and shows what the server did not accept. */
export function useForm<Values extends object>(
  initial: Values,
  onSend: (values: Values) => Promise<unknown>,
) {
  const [values, setValues] = useState(initial);
  const [error, setError] = useState<unknown>(null);
  const [isBusy, setBusy] = useState(false);
  const wrong = fieldProblems(error);

  return {
    values,
    set: (changes: Partial<Values>) => setValues((old) => ({ ...old, ...changes })),
    isBusy,
    problem: error ? problem(error) : null,
    wrong: (name: string): string | undefined => wrong[name],
    async submit(event: FormEvent) {
      event.preventDefault();
      event.stopPropagation();
      if (isBusy) return;
      setBusy(true);
      setError(null);
      try {
        await onSend(values);
      } catch (caught) {
        setError(caught);
      } finally {
        setBusy(false);
      }
    },
  };
}

export function FormBody<Values extends object>({
  form,
  action,
  isDangerous,
  other,
  onCancel,
  children,
}: {
  form: Form<Values>;
  action: string;
  isDangerous?: boolean;
  /** Another button next to the main one. */
  other?: ReactNode;
  onCancel?: () => void;
  children: ReactNode;
}) {
  return (
    <form className="form" onSubmit={form.submit}>
      {children}
      {form.problem && (
        <p className="form-error" role="alert">
          {form.problem}
        </p>
      )}
      <div className="form-actions">
        <Button
          type="submit"
          variant={isDangerous ? 'danger' : 'primary'}
          isBusy={form.isBusy}
        >
          {action}
        </Button>
        {other}
        {onCancel && <Button onClick={onCancel}>{t('action.back')}</Button>}
      </div>
    </form>
  );
}

export function Field({
  label,
  hint,
  error,
  isOptional,
  children,
}: {
  label: string;
  hint?: ReactNode;
  error?: string;
  isOptional?: boolean;
  children: (attributes: { id: string; 'aria-invalid'?: true; 'aria-describedby'?: string }) => ReactNode;
}) {
  const id = useId();
  const note = error ?? hint;
  return (
    <div className="field">
      <label htmlFor={id}>
        {label}
        {isOptional && <span className="field__optional"> {t('common.optional')}</span>}
      </label>
      {children({
        id,
        'aria-invalid': error ? true : undefined,
        'aria-describedby': note ? `${id}-note` : undefined,
      })}
      {note && (
        <p id={`${id}-note`} className={error ? 'field__error' : 'field__hint'}>
          {note}
        </p>
      )}
    </div>
  );
}

type Common<Values extends object, Name> = {
  form: Form<Values>;
  name: Name;
  label: string;
  hint?: ReactNode;
  isOptional?: boolean;
};

export function TextField<Values extends object>({
  form,
  name,
  label,
  hint,
  isOptional,
  ...rest
}: Common<Values, Text<Values>> & Omit<InputHTMLAttributes<HTMLInputElement>, 'form' | 'name'>) {
  return (
    <Field label={label} hint={hint} error={form.wrong(name)} isOptional={isOptional}>
      {(attributes) => (
        <input
          {...rest}
          {...attributes}
          required={!isOptional}
          value={form.values[name] as string}
          onChange={(event) => form.set({ [name]: event.target.value } as Partial<Values>)}
        />
      )}
    </Field>
  );
}

export function PhoneField<Values extends object>(props: Common<Values, Text<Values>>) {
  return <TextField {...props} type="tel" autoComplete="off" placeholder="90 123 45 67" />;
}

/** People do not see it, robots fill it in: the server then throws the form away. */
export function TrapField<Values extends { website: string }>({ form }: { form: Form<Values> }) {
  return (
    <input
      className="visually-hidden"
      name="website"
      tabIndex={-1}
      autoComplete="off"
      aria-hidden
      value={form.values.website}
      onChange={({ target }) => form.set({ website: target.value } as Partial<Values>)}
    />
  );
}

/** Digits are grouped while typing: 600 000. The value has no spaces. */
export function MoneyField<Values extends object>({
  form,
  name,
  label,
  hint,
  isOptional,
  autoFocus,
}: Common<Values, Text<Values>> & { autoFocus?: boolean }) {
  const value = form.values[name] as string;
  return (
    <Field label={label} hint={hint} error={form.wrong(name)} isOptional={isOptional}>
      {(attributes) => (
        <input
          {...attributes}
          inputMode="decimal"
          autoComplete="off"
          autoFocus={autoFocus}
          required={!isOptional}
          value={groupDigits(value)}
          onChange={(event) =>
            form.set({ [name]: cleanNumber(event.target.value) } as Partial<Values>)
          }
        />
      )}
    </Field>
  );
}

export function groupDigits(value: string): string {
  const [whole = '', part] = value.split('.');
  const grouped = whole.replace(/\B(?=(\d{3})+$)/g, ' ');
  return part === undefined ? grouped : `${grouped}.${part}`;
}

export function cleanNumber(typed: string): string {
  const [whole = '', ...parts] = typed.replace(/,/g, '.').replace(/[^\d.-]/g, '').split('.');
  return parts.length ? `${whole}.${parts.join('').slice(0, 2)}` : whole;
}

/** "600000.00" from the server -> "600000" in the field. */
export function plainNumber(value: string | null | undefined): string {
  return value ? value.replace(/\.00$/, '') : '';
}

export function TextAreaField<Values extends object>({
  form,
  name,
  label,
  hint,
  isOptional,
  rows = 3,
  maxLength,
}: Common<Values, Text<Values>> & { rows?: number; maxLength?: number }) {
  return (
    <Field label={label} hint={hint} error={form.wrong(name)} isOptional={isOptional}>
      {(attributes) => (
        <textarea
          {...attributes}
          rows={rows}
          maxLength={maxLength}
          required={!isOptional}
          value={form.values[name] as string}
          onChange={(event) => form.set({ [name]: event.target.value } as Partial<Values>)}
        />
      )}
    </Field>
  );
}

export type Option = { value: string; label: string };

export function toOptions(rows: { id: string; name: string }[]): Option[] {
  return rows.map(({ id, name }) => ({ value: id, label: name }));
}

/** Without `empty` the field starts with "Choose" and cannot be left so. */
export function SelectField<Values extends object>({
  form,
  name,
  label,
  hint,
  isOptional,
  options,
  empty,
  onChange,
}: Common<Values, Text<Values>> & {
  options: Option[];
  empty?: string;
  onChange?: (value: string) => void;
}) {
  const value = form.values[name] as string;
  return (
    <Field label={label} hint={hint} error={form.wrong(name)} isOptional={isOptional}>
      {(attributes) => (
        <select
          {...attributes}
          required={!isOptional && empty === undefined}
          value={value}
          onChange={(event) => {
            form.set({ [name]: event.target.value } as Partial<Values>);
            onChange?.(event.target.value);
          }}
        >
          {(isOptional || empty !== undefined || !value) && (
            <option value="">{empty ?? t('action.choose')}</option>
          )}
          {options.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      )}
    </Field>
  );
}

export function CheckField<Values extends object>({
  form,
  name,
  label,
  hint,
  isRequired,
}: Omit<Common<Values, Flag<Values>>, 'isOptional'> & {
  /** The form is sent only with the tick. */
  isRequired?: boolean;
}) {
  const id = useId();
  return (
    <div className="check">
      <input
        id={id}
        type="checkbox"
        required={isRequired}
        checked={form.values[name] as boolean}
        onChange={(event) => form.set({ [name]: event.target.checked } as Partial<Values>)}
      />
      <label htmlFor={id}>
        {label}
        {hint && <span className="field__hint">{hint}</span>}
      </label>
    </div>
  );
}

/** One of a few, all of them visible: the quickest choice on a phone. */
export function ChoiceField<Values extends object>({
  form,
  name,
  label,
  options,
  isRequired,
}: Omit<Common<Values, Text<Values>>, 'isOptional' | 'hint'> & {
  options: Option[];
  /** Nothing is chosen at the beginning, and something has to be. */
  isRequired?: boolean;
}) {
  const id = useId();
  return (
    <fieldset className="field choice">
      <legend>{label}</legend>
      <div className="choice__options">
        {options.map((option) => (
          <label key={option.value}>
            <input
              type="radio"
              name={id}
              required={isRequired}
              checked={form.values[name] === option.value}
              onChange={() => form.set({ [name]: option.value } as Partial<Values>)}
            />
            <span>{option.label}</span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

/** A few of many, all of them visible. */
export function Checks({
  label,
  options,
  chosen,
  error,
  onChange,
}: {
  label: string;
  options: { id: string; name: string; isDisabled?: boolean }[];
  chosen: string[];
  error?: string;
  onChange: (chosen: string[]) => void;
}) {
  return (
    <fieldset className="field choice">
      <legend>{label}</legend>
      <div className="choice__options">
        {options.map(({ id, name, isDisabled }) => (
          <label key={id}>
            <input
              type="checkbox"
              checked={chosen.includes(id)}
              disabled={isDisabled}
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

/** An empty field means "no value" for the server. */
export function orNull(value: string): string | null {
  return value.trim() === '' ? null : value;
}
