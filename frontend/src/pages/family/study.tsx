import { ArrowLeft, Award } from 'lucide-react';
import { Link, Navigate } from 'react-router';
import { $api, type Schema } from '@/api/client';
import { useTelegram } from '@/api/telegram';
import { t } from '@/i18n';
import { formatDate, formatDay, localDay } from '@/i18n/format';
import { launch } from '@/telegram';
import { LinkButton } from '@/ui/button';
import { Chip, Load, Sheet, useFilters, type Tone } from '@/ui/page';
import { HomeworkText, OutLink } from '@/pages/study/lesson-study';
import { ProgressView } from '@/pages/study/progress';
import { FamilyFrame } from './frame';

type Study = Schema['FamilyStudy'];
type Homework = Study['homework'][number];

const TONE: Record<Schema['HomeworkStatus'], Tone> = { done: 'good', partly: 'warn', missed: 'bad' };
const GRADES = 8;

function useStudy(id: string, isReady = true) {
  return $api.useQuery(
    'get',
    '/family/students/{student_id}/study',
    { params: { path: { student_id: id } } },
    { enabled: isReady },
  );
}

/** On the first page: what has to be done for the next lesson. */
export function StudyCard({ studentId }: { studentId: string }) {
  const { data } = useStudy(studentId);
  if (!data) return null;
  const waiting = data.homework.filter(({ status }) => status === null).slice(0, 2);
  const hasMore =
    data.groups.length + data.exams.length + data.homework.length + data.materials.length > 0;
  if (!hasMore && !data.certificates.length) return null;
  return (
    <Sheet title={t('family.study')}>
      {waiting.map((row) => (
        <Given key={`${row.group}${row.given_at}`} row={row} />
      ))}
      <LinkButton to={`/family/study?student=${studentId}`}>{t('family.studyMore')}</LinkButton>
    </Sheet>
  );
}

export function FamilyStudyPage() {
  const id = useFilters().get('student');
  const signedIn = useTelegram();
  const query = useStudy(id, signedIn.isSuccess && Boolean(id));
  if (!launch || !id || (signedIn.data && !signedIn.data.family))
    return <Navigate to="/tg" replace />;
  return (
    <FamilyFrame>
      <Link className="family__back" to={`/family?student=${id}`}>
        <ArrowLeft aria-hidden />
        {t('action.back')}
      </Link>
      <h1>{t('family.study')}</h1>
      <Load query={signedIn}>
        {() => <Load query={query}>{(study) => <Everything study={study} />}</Load>}
      </Load>
    </FamilyFrame>
  );
}

function Given({ row }: { row: Homework }) {
  return (
    <article className="family__homework">
      <header>
        <small>
          {row.group}, {formatDay(localDay(row.given_at))}
        </small>
        {row.status && <Chip tone={TONE[row.status]}>{t(`homework.${row.status}`)}</Chip>}
      </header>
      <HomeworkText homework={row} />
    </article>
  );
}

function Everything({ study }: { study: Study }) {
  const { homework, grades, materials, certificates } = study;
  return (
    <>
      {homework.length > 0 && (
        <Sheet title={t('homework.title')}>
          {homework.slice(0, 3).map((row) => (
            <Given key={`${row.group}${row.given_at}`} row={row} />
          ))}
          {homework.length > 3 && (
            <details className="more">
              <summary>{t('family.before', { count: homework.length - 3 })}</summary>
              {homework.slice(3).map((row) => (
                <Given key={`${row.group}${row.given_at}`} row={row} />
              ))}
            </details>
          )}
        </Sheet>
      )}
      {grades.length > 0 && (
        <Sheet title={t('family.grades')}>
          <ul className="family__grades">
            {grades.slice(0, GRADES).map((row, index) => (
              <li key={`${row.day}${row.group}${index}`}>
                <b data-grade={row.grade}>{row.grade}</b>
                <span>
                  {row.topic ?? row.group}
                  <small>{formatDay(row.day)}</small>
                </span>
              </li>
            ))}
          </ul>
        </Sheet>
      )}
      <Sheet isFlush title={t('family.quarter')}>
        <ProgressView progress={study} />
      </Sheet>
      {materials.length > 0 && (
        <Sheet title={t('material.many')}>
          <ul className="materials">
            {materials.map((row) => (
              <li key={row.id}>
                <div>
                  <OutLink href={row.link}>{row.name}</OutLink>
                  <small>{[row.group, row.topic].filter(Boolean).join(', ')}</small>
                </div>
              </li>
            ))}
          </ul>
        </Sheet>
      )}
      {certificates.length > 0 && (
        <Sheet title={t('certificate.many')}>
          <ul className="materials">
            {certificates.map((row) => (
              <li key={row.id}>
                <div>
                  <Link to={`/certificate/${row.id}`} className="out-link">
                    <span>{[row.course_name, row.result].filter(Boolean).join(', ')}</span>
                    <Award aria-hidden />
                  </Link>
                  <small>{formatDate(row.issued_on)}</small>
                </div>
              </li>
            ))}
          </ul>
        </Sheet>
      )}
    </>
  );
}
