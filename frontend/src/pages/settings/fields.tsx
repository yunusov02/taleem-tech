import { Pencil, Plus, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { $api, api, type Schema } from '@/api/client';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { Button } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import { CheckField, FormBody, SelectField, TextAreaField, TextField, useForm } from '@/ui/form';
import { Menu } from '@/ui/menu';
import { ask, toast, useAction } from '@/ui/overlays';
import { Load, Sheet } from '@/ui/page';
import { keyOf } from './key-of';

type CustomField = Schema['CustomFieldRead'];
type Entity = Schema['CustomFieldEntity'];
const ENTITIES: Entity[] = ['student', 'lead'];
const TYPES: CustomField['type'][] = ['text', 'number', 'date', 'boolean', 'select'];

export function FieldSettings() {
  return ENTITIES.map((entity) => <FieldList key={entity} entity={entity} />);
}

function FieldList({ entity }: { entity: Entity }) {
  const { run } = useAction();
  const [opened, setOpened] = useState<CustomField | 'new' | null>(null);
  const query = $api.useQuery('get', '/custom-fields', { params: { query: { entity } } });

  async function remove({ id, label }: CustomField) {
    const isSure = await ask({
      title: t('common.deleteSure', { name: label }),
      text: t('field.deleteText'),
      action: t('action.delete'),
      isDangerous: true,
    });
    if (!isSure) return;
    const params = { path: { field_id: id } };
    await run(
      () => send(api.DELETE('/custom-fields/{field_id}', { params })),
      t('common.deleted'),
    );
  }

  return (
    <Sheet
      title={t(`field.${entity}`)}
      actions={
        <Button size="small" icon={Plus} onClick={() => setOpened('new')}>
          {t('field.new')}
        </Button>
      }
    >
      <Load query={query}>
        {(fields) => (
          <>
            {fields.length ? (
              <ul className="rows">
                {fields.map((field) => (
                  <li key={field.id}>
                    <span>
                      <strong>{field.label}</strong>
                      <small>
                        {[
                          t(`field.type.${field.type}`),
                          field.options.join(', '),
                          field.is_required && t('field.required'),
                        ]
                          .filter(Boolean)
                          .join('. ')}
                      </small>
                    </span>
                    <Menu
                      label={t('action.manage')}
                      actions={[
                        {
                          label: t('action.edit'),
                          icon: Pencil,
                          onSelect: () => setOpened(field),
                        },
                        {
                          label: t('action.delete'),
                          icon: Trash2,
                          isDangerous: true,
                          onSelect: () => remove(field),
                        },
                      ]}
                    />
                  </li>
                ))}
              </ul>
            ) : (
              <p className="muted">{t('field.empty')}</p>
            )}
            {opened && (
              <FieldDialog
                entity={entity}
                fields={fields}
                field={opened === 'new' ? undefined : opened}
                onClose={() => setOpened(null)}
              />
            )}
          </>
        )}
      </Load>
    </Sheet>
  );
}

function FieldDialog({
  entity,
  fields,
  field,
  onClose,
}: {
  entity: Entity;
  fields: CustomField[];
  field?: CustomField;
  onClose: () => void;
}) {
  const form = useForm(
    {
      label: field?.label ?? '',
      type: field?.type ?? ('text' as CustomField['type']),
      options: field?.options.join('\n') ?? '',
      is_required: field?.is_required ?? false,
    },
    async ({ label, type, options, is_required }) => {
      const body = {
        label,
        is_required,
        options:
          type === 'select' ? options.split('\n').map((line) => line.trim()).filter(Boolean) : [],
      };
      if (field) {
        const params = { path: { field_id: field.id } };
        await send(api.PATCH('/custom-fields/{field_id}', { params, body }));
      } else {
        const key = keyOf(
          label,
          fields.map((one) => one.key),
        );
        const position = Math.max(0, ...fields.map((one) => one.position)) + 1;
        await send(api.POST('/custom-fields', { body: { ...body, entity, key, type, position } }));
      }
      toast(field ? t('common.saved') : t('common.added'));
      onClose();
    },
  );
  return (
    <Dialog title={field ? t('action.edit') : t('field.new')} onClose={onClose}>
      <FormBody
        form={form}
        action={field ? t('action.save') : t('action.add')}
        onCancel={onClose}
      >
        <div className="form-row">
          <TextField form={form} name="label" label={t('field.label')} maxLength={100} autoFocus />
          {!field && (
            <SelectField
              form={form}
              name="type"
              label={t('field.type')}
              options={TYPES.map((value) => ({ value, label: t(`field.type.${value}`) }))}
            />
          )}
        </div>
        {form.values.type === 'select' && (
          <TextAreaField
            form={form}
            name="options"
            label={t('field.options')}
            hint={t('field.optionsHint')}
            rows={4}
          />
        )}
        <CheckField form={form} name="is_required" label={t('field.required')} />
      </FormBody>
    </Dialog>
  );
}
