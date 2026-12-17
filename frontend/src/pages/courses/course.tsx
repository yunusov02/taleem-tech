import { Pencil, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { useNavigate, useParams } from 'react-router';
import { $api, api, type Schema } from '@/api/client';
import { useCourses } from '@/api/lists';
import { useCan } from '@/api/me';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { Button, IconButton, LinkButton } from '@/ui/button';
import { FormBody, useForm } from '@/ui/form';
import { ListEditor, type Row } from '@/ui/list-editor';
import { ask, toast, useAction } from '@/ui/overlays';
import { Chip, Facts, Load, Page, Sheet } from '@/ui/page';
import { priceOf } from '@/pages/groups/groups';
import { Materials } from '@/pages/study/materials';
import { CourseDialog } from './course-form';

type Course = Schema['CourseRead'];

export function CoursePage() {
  const { id = '' } = useParams();
  const query = $api.useQuery('get', '/courses/{course_id}', {
    params: { path: { course_id: id } },
  });
  return <Load query={query}>{(course) => <CourseCard course={course} />}</Load>;
}

function CourseCard({ course }: { course: Course }) {
  const can = useCan();
  const canManage = can('courses.manage');
  const navigate = useNavigate();
  const { run } = useAction();
  const parent = useCourses().find(({ id }) => id === course.parent_id);
  const [isEditing, setEditing] = useState(false);

  async function remove() {
    const isSure = await ask({
      title: t('common.deleteSure', { name: course.name }),
      action: t('action.delete'),
      isDangerous: true,
    });
    if (!isSure) return;
    const params = { path: { course_id: course.id } };
    const isDone = await run(
      () => send(api.DELETE('/courses/{course_id}', { params }), { isLeaving: true }),
      t('common.deleted'),
    );
    if (isDone) navigate('/courses');
  }

  return (
    <Page
      title={course.name}
      back={{ to: '/courses', label: t('menu.courses') }}
      note={!course.is_active && <Chip tone="off">{t('course.off')}</Chip>}
      actions={
        <>
          {can('groups.read') && (
            <LinkButton to={`/groups?course=${course.id}`}>{t('course.groups')}</LinkButton>
          )}
          {canManage && (
            <>
              <IconButton
                icon={Pencil}
                label={t('action.edit')}
                onClick={() => setEditing(true)}
              />
              <IconButton icon={Trash2} label={t('action.delete')} onClick={remove} />
            </>
          )}
        </>
      }
    >
      <div className="columns">
        <div>
          <Topics courseId={course.id} canManage={canManage} />
          <Materials courseId={course.id} />
        </div>
        <Sheet>
          <Facts
            rows={[
              [t('group.price'), priceOf(course)],
              [t('course.level'), course.level],
              [t('course.duration'), course.duration_months],
              [t('course.lessons'), course.lessons_count],
              [t('course.parent'), parent?.name],
              [t('course.description'), course.description],
            ]}
          />
        </Sheet>
      </div>
      {isEditing && <CourseDialog course={course} onClose={() => setEditing(false)} />}
    </Page>
  );
}

function Topics({ courseId, canManage }: { courseId: string; canManage: boolean }) {
  const [isEditing, setEditing] = useState(false);
  const query = $api.useQuery('get', '/courses/{course_id}/topics', {
    params: { path: { course_id: courseId } },
  });
  return (
    <Sheet
      title={t('course.topics')}
      actions={
        canManage &&
        !isEditing && (
          <Button size="small" icon={Pencil} onClick={() => setEditing(true)}>
            {t('action.edit')}
          </Button>
        )
      }
    >
      <Load query={query}>
        {(topics) =>
          isEditing ? (
            <TopicsForm courseId={courseId} topics={topics} onClose={() => setEditing(false)} />
          ) : topics.length ? (
            <ol className="topics">
              {topics.map((topic) => (
                <li key={topic.id}>{topic.name}</li>
              ))}
            </ol>
          ) : (
            <p className="muted">{t('course.noTopics')}</p>
          )
        }
      </Load>
    </Sheet>
  );
}

function TopicsForm({
  courseId,
  topics,
  onClose,
}: {
  courseId: string;
  topics: Schema['TopicRead'][];
  onClose: () => void;
}) {
  type Topic = Row & { description: string | null };
  const form = useForm({ topics: topics as Topic[] }, async (values) => {
    await send(
      api.PUT('/courses/{course_id}/topics', {
        params: { path: { course_id: courseId } },
        body: {
          topics: values.topics.map(({ id, name, description }) => ({ id, name, description })),
        },
      }),
    );
    toast(t('common.saved'));
    onClose();
  });
  return (
    <FormBody form={form} action={t('action.save')} onCancel={onClose}>
      <p className="muted">{t('course.pasteHint')}</p>
      <ListEditor
        rows={form.values.topics}
        onChange={(next) => form.set({ topics: next })}
        makeRow={(name): Topic => ({ id: null, name, description: null })}
        itemLabel={t('course.topic')}
        addLabel={t('course.addTopic')}
        maxLength={200}
      />
    </FormBody>
  );
}
