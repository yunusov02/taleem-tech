import { Link } from 'react-router';
import type { Schema } from '@/api/client';
import { t } from '@/i18n';
import { formatTime } from '@/i18n/format';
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

/** Lessons of one day, one after another. */
export function Agenda({ lessons }: { lessons: Lesson[] }) {
  return (
    <ul className="agenda">
      {lessons.map((lesson) => (
        <li key={lesson.id}>
          <Link to={`/lessons/${lesson.id}`}>
            <time className="number">
              {formatTime(lesson.starts_at)}
              <small>{formatTime(lesson.ends_at)}</small>
            </time>
            <span className="agenda__what">
              <strong>{lesson.group.name}</strong>
              <small>{[teacherOf(lesson), lesson.room?.name].filter(Boolean).join(', ')}</small>
            </span>
            <LessonState lesson={lesson} />
          </Link>
        </li>
      ))}
    </ul>
  );
}
