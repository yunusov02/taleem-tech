import type { Schema } from '@/api/client';
import { t } from '@/i18n';
import { Chip } from '@/ui/page';

type Lesson = Schema['LessonRead'];

/** It is over, but nobody has said who came. The same rule as on the server. */
export function isUnmarked(lesson: Lesson): boolean {
  return lesson.status === 'planned' && Date.parse(lesson.ends_at) < Date.now();
}

export function LessonState({ lesson }: { lesson: Lesson }) {
  if (isUnmarked(lesson)) return <Chip tone="warn">{t('lesson.unmarked')}</Chip>;
  const tone = { planned: 'info', held: 'good', cancelled: 'off' } as const;
  return <Chip tone={tone[lesson.status]}>{t(`lessonStatus.${lesson.status}`)}</Chip>;
}

export function teacherOf(lesson: Lesson): string {
  return (lesson.substitute_teacher ?? lesson.teacher)?.name ?? '';
}
