import { $api, type Schema } from '@/api/client';
import { t } from '@/i18n';
import { formatDate, formatNumber } from '@/i18n/format';
import { Field } from './form';

export type CustomValues = Record<string, unknown>;
type CustomField = Schema['CustomFieldRead'];

function useCustomFields(entity: Schema['CustomFieldEntity']) {
  return $api.useQuery('get', '/custom-fields', { params: { query: { entity } } }).data ?? [];
}

/** The fields that a centre has added for itself. */
export function CustomFields({
  entity,
  values,
  onChange,
}: {
  entity: Schema['CustomFieldEntity'];
  values: CustomValues;
  onChange: (values: CustomValues) => void;
}) {
  return useCustomFields(entity).map((field) => (
    <CustomInput
      key={field.key}
      field={field}
      value={values[field.key]}
      onChange={(value) => onChange({ ...values, [field.key]: value })}
    />
  ));
}

function CustomInput({
  field,
  value,
  onChange,
}: {
  field: CustomField;
  value: unknown;
  onChange: (value: unknown) => void;
}) {
  const text = value === undefined || value === null ? '' : String(value);
  const options =
    field.type === 'boolean'
      ? [
          { value: 'true', label: t('common.yes') },
          { value: 'false', label: t('common.no') },
        ]
      : field.type === 'select'
        ? field.options.map((option) => ({ value: option, label: option }))
        : null;
  return (
    <Field label={field.label} isOptional={!field.is_required}>
      {(attributes) =>
        options ? (
          <select
            {...attributes}
            required={field.is_required}
            value={text}
            onChange={({ target }) =>
              onChange(
                target.value === ''
                  ? null
                  : field.type === 'boolean'
                    ? target.value === 'true'
                    : target.value,
              )
            }
          >
            <option value="">{t('action.choose')}</option>
            {options.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        ) : (
          <input
            {...attributes}
            required={field.is_required}
            type={field.type === 'text' ? 'text' : field.type}
            step={field.type === 'number' ? 'any' : undefined}
            value={text}
            onChange={({ target }) =>
              onChange(
                target.value === ''
                  ? null
                  : field.type === 'number'
                    ? Number(target.value)
                    : target.value,
              )
            }
          />
        )
      }
    </Field>
  );
}

/** Rows for `Facts`. */
export function useCustomFacts(
  entity: Schema['CustomFieldEntity'],
  values: CustomValues,
): [string, string | null][] {
  return useCustomFields(entity).map(({ key, label, type }) => {
    const value = values[key];
    if (value === undefined || value === null) return [label, null];
    if (type === 'boolean') return [label, value ? t('common.yes') : t('common.no')];
    if (type === 'date') return [label, formatDate(String(value))];
    if (type === 'number') return [label, formatNumber(Number(value))];
    return [label, String(value)];
  });
}
