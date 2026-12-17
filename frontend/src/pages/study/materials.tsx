import { Pencil, Plus, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { $api, api, type Schema } from '@/api/client';
import { useCan } from '@/api/me';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { Button, IconButton } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import {
  CheckField,
  FormBody,
  orNull,
  SelectField,
  TextField,
  toOptions,
  useForm,
} from '@/ui/form';
import { ask, toast, useAction } from '@/ui/overlays';
import { Load, Sheet } from '@/ui/page';
import { OutLink } from './lesson-study';

type Material = Schema['MaterialRead'];

/** Of a course, or of one group: then what the course has is shown too. */
export function Materials({ courseId, groupId }: { courseId: string; groupId?: string }) {
  const can = useCan();
  const [opened, setOpened] = useState<Material | 'new' | null>(null);
  const { run } = useAction();
  const query = $api.useQuery('get', '/materials', {
    params: { query: groupId ? { group_id: groupId } : { course_id: courseId } },
  });
  const canAdd = groupId
    ? can(['courses.manage', 'attendance.mark', 'groups.manage'])
    : can('courses.manage');
  const canChange = (row: Material) => canAdd && (can('courses.manage') || !!row.group_id);

  async function remove({ id, name }: Material) {
    const isSure = await ask({
      title: t('common.deleteSure', { name }),
      action: t('action.delete'),
      isDangerous: true,
    });
    const params = { path: { material_id: id } };
    if (isSure)
      await run(
        () => send(api.DELETE('/materials/{material_id}', { params })),
        t('common.deleted'),
      );
  }

  return (
    <Sheet
      title={t('material.many')}
      actions={
        canAdd && (
          <Button size="small" icon={Plus} onClick={() => setOpened('new')}>
            {t('material.add')}
          </Button>
        )
      }
    >
      <Load query={query}>
        {(rows) =>
          rows.length ? (
            <ul className="materials">
              {rows.map((row) => (
                <li key={row.id}>
                  <div>
                    <OutLink href={row.link}>{row.name}</OutLink>
                    <small>
                      {[
                        row.topic?.name,
                        groupId && !row.group_id && t('material.ofCourse'),
                        !row.for_students && t('material.forTeachers'),
                      ]
                        .filter(Boolean)
                        .join(', ')}
                    </small>
                  </div>
                  {canChange(row) && (
                    <div className="row-actions">
                      <IconButton
                        icon={Pencil}
                        label={`${t('action.edit')}: ${row.name}`}
                        onClick={() => setOpened(row)}
                      />
                      <IconButton
                        icon={Trash2}
                        label={`${t('action.delete')}: ${row.name}`}
                        onClick={() => remove(row)}
                      />
                    </div>
                  )}
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">{t('material.none')}</p>
          )
        }
      </Load>
      {opened && (
        <MaterialDialog
          courseId={courseId}
          groupId={groupId}
          material={opened === 'new' ? undefined : opened}
          onClose={() => setOpened(null)}
        />
      )}
    </Sheet>
  );
}

function MaterialDialog({
  courseId,
  groupId,
  material,
  onClose,
}: {
  courseId: string;
  groupId?: string;
  material?: Material;
  onClose: () => void;
}) {
  const topics = $api.useQuery('get', '/courses/{course_id}/topics', {
    params: { path: { course_id: courseId } },
  }).data;
  const form = useForm(
    {
      name: material?.name ?? '',
      link: material?.link ?? '',
      topic_id: material?.topic?.id ?? '',
      for_students: material?.for_students ?? true,
    },
    async ({ topic_id, ...values }) => {
      const body = { ...values, topic_id: orNull(topic_id) };
      const params = { path: { material_id: material?.id ?? '' } };
      await send(
        material
          ? api.PATCH('/materials/{material_id}', { params, body })
          : api.POST('/materials', {
              body: { ...body, ...(groupId ? { group_id: groupId } : { course_id: courseId }) },
            }),
      );
      toast(t(material ? 'common.saved' : 'material.added'));
      onClose();
    },
  );
  return (
    <Dialog title={material?.name ?? t('material.new')} onClose={onClose}>
      <FormBody
        form={form}
        action={t(material ? 'action.save' : 'material.add')}
        onCancel={onClose}
      >
        <TextField form={form} name="name" label={t('material.name')} maxLength={150} />
        <TextField
          form={form}
          name="link"
          label={t('study.link')}
          hint={t('study.linkHint')}
          type="url"
        />
        {!!topics?.length && (
          <SelectField
            form={form}
            name="topic_id"
            label={t('lesson.topic')}
            options={toOptions(topics)}
            isOptional
            empty={t('material.noTopic')}
          />
        )}
        <CheckField form={form} name="for_students" label={t('material.forStudents')} />
      </FormBody>
    </Dialog>
  );
}
