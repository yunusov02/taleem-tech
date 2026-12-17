import { Pencil, Plus, Trash2 } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { Link, useNavigate, useParams } from 'react-router';
import { $api, api, type Schema } from '@/api/client';
import { useCan } from '@/api/me';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { formatDate, formatDay, formatNumber, today } from '@/i18n/format';
import { Button, IconButton } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import { ChoiceField, FormBody, TextField, useForm } from '@/ui/form';
import { ask, toast, useAction } from '@/ui/overlays';
import { Chip, Empty, Load, Page, Pager, Sheet, useFilters } from '@/ui/page';
import { Table } from '@/ui/table';

type Exam = Schema['ExamDetail'];
type Row = Schema['ExamRow'];
type Kind = Schema['ExamKind'];
const KINDS: Kind[] = ['points', 'ielts', 'cefr', 'dtm'];

const MAY_EXAMINE = ['attendance.mark', 'groups.manage'] as const;

export function GroupExams({ groupId }: { groupId: string }) {
  const canExamine = useCan()([...MAY_EXAMINE]);
  const filters = useFilters();
  const [isAdding, setAdding] = useState(false);
  const query = $api.useQuery('get', '/exams', {
    params: { query: { group_id: groupId, ...filters.paging } },
  });
  return (
    <Sheet
      isFlush
      title={t('exam.many')}
      actions={
        canExamine && (
          <Button size="small" icon={Plus} onClick={() => setAdding(true)}>
            {t('exam.add')}
          </Button>
        )
      }
    >
      <Load query={query}>
        {({ items, total }) =>
          items.length ? (
            <>
              <Table
                rows={items}
                rowKey={(row) => row.id}
                to={(row) => `/exams/${row.id}`}
                columns={[
                  { title: t('exam.one'), cell: (row) => row.name },
                  { title: t('common.date'), cell: (row) => formatDate(row.held_on) },
                  {
                    title: t('exam.takers'),
                    cell: (row) =>
                      row.results_count || <Chip tone="warn">{t('exam.noResults')}</Chip>,
                  },
                  {
                    title: t('exam.average'),
                    cell: (row) =>
                      row.average && t('exam.outOf', { score: row.average, highest: row.highest }),
                    isNumber: true,
                  },
                ]}
              />
              <Pager total={total} filters={filters} />
            </>
          ) : (
            <Empty text={t('exam.none')} />
          )
        }
      </Load>
      {isAdding && <NewExamDialog groupId={groupId} onClose={() => setAdding(false)} />}
    </Sheet>
  );
}

function NewExamDialog({ groupId, onClose }: { groupId: string; onClose: () => void }) {
  const navigate = useNavigate();
  const form = useForm(
    { name: '', kind: 'points' as Kind, max_score: '100', held_on: today() },
    async ({ name, kind, max_score, held_on }) => {
      const exam = await send(
        api.POST('/exams', {
          body: {
            group_id: groupId,
            name,
            kind,
            held_on,
            max_score: kind === 'points' ? max_score.replace(',', '.') : null,
          },
        }),
      );
      toast(t('exam.added'));
      navigate(`/exams/${exam.id}`);
    },
  );
  const { kind } = form.values;
  return (
    <Dialog title={t('exam.new')} onClose={onClose}>
      <FormBody form={form} action={t('exam.add')} onCancel={onClose}>
        <ChoiceField
          form={form}
          name="kind"
          label={t('exam.kind')}
          options={KINDS.map((value) => ({ value, label: t(`examKind.${value}`) }))}
        />
        <p className="field__hint">{t(`examKind.${kind}Hint`)}</p>
        <TextField
          form={form}
          name="name"
          label={t('exam.name')}
          placeholder={t(`examKind.${kind}Example`)}
          maxLength={100}
        />
        {kind === 'points' && (
          <TextField
            form={form}
            name="max_score"
            label={t('exam.highest')}
            inputMode="decimal"
          />
        )}
        <TextField form={form} name="held_on" label={t('exam.heldOn')} type="date" />
      </FormBody>
    </Dialog>
  );
}

// --- one exam -------------------------------------------------------------

export function ExamPage() {
  const { id = '' } = useParams();
  const query = $api.useQuery('get', '/exams/{exam_id}', { params: { path: { exam_id: id } } });
  return <Load query={query}>{(exam) => <ExamCard exam={exam} />}</Load>;
}

function ExamCard({ exam }: { exam: Exam }) {
  const canExamine = useCan()([...MAY_EXAMINE]);
  const navigate = useNavigate();
  const { run } = useAction();
  const [isEditing, setEditing] = useState(false);
  const back = `/groups/${exam.group.id}?tab=exams`;

  async function remove() {
    const isSure = await ask({
      title: t('common.deleteSure', { name: exam.name }),
      text: t('exam.deleteText'),
      action: t('action.delete'),
      isDangerous: true,
    });
    if (!isSure) return;
    const params = { path: { exam_id: exam.id } };
    const isDone = await run(
      () => send(api.DELETE('/exams/{exam_id}', { params }), { isLeaving: true }),
      t('common.deleted'),
    );
    if (isDone) navigate(back);
  }

  return (
    <Page
      title={exam.name}
      back={{ to: back, label: exam.group.name }}
      note={
        <>
          <span>
            {t(`examKind.${exam.kind}`)}, {formatDay(exam.held_on)}
          </span>
          {exam.average && (
            <span>
              {t('exam.average')}:{' '}
              {t('exam.outOf', { score: exam.average, highest: exam.highest })}
            </span>
          )}
        </>
      }
      actions={
        canExamine && (
          <>
            <IconButton
              icon={Pencil}
              label={t('action.edit')}
              onClick={() => setEditing(true)}
            />
            <IconButton icon={Trash2} label={t('action.delete')} onClick={remove} />
          </>
        )
      }
    >
      {exam.rows.length ? (
        // A new key: after saving, the form starts from what the server has.
        <Results key={JSON.stringify(exam.rows)} exam={exam} canExamine={canExamine} />
      ) : (
        <Sheet>
          <Empty text={t('exam.nobody')} />
        </Sheet>
      )}
      {isEditing && <ExamDialog exam={exam} onClose={() => setEditing(false)} />}
    </Page>
  );
}

function ExamDialog({ exam, onClose }: { exam: Exam; onClose: () => void }) {
  const form = useForm({ name: exam.name, held_on: exam.held_on }, async (body) => {
    const params = { path: { exam_id: exam.id } };
    await send(api.PATCH('/exams/{exam_id}', { params, body }));
    toast(t('common.saved'));
    onClose();
  });
  return (
    <Dialog title={exam.name} onClose={onClose}>
      <FormBody form={form} action={t('action.save')} onCancel={onClose}>
        <TextField form={form} name="name" label={t('exam.name')} maxLength={100} />
        <TextField form={form} name="held_on" label={t('exam.heldOn')} type="date" />
      </FormBody>
    </Dialog>
  );
}

type Typed = Record<string, Record<string, string>>;

function Results({ exam, canExamine }: { exam: Exam; canExamine: boolean }) {
  const { run, isBusy } = useAction();
  const names = exam.parts.map(({ name }) => name);
  const before = (row: Row) =>
    Object.fromEntries(names.map((name) => [name, row.parts?.[name] ?? '']));
  const [typed, setTyped] = useState<Typed>(() =>
    Object.fromEntries(exam.rows.map((row) => [row.student.id, before(row)])),
  );
  const valueOf = (row: Row, name: string) => typed[row.student.id]?.[name] ?? '';
  const changed = exam.rows.filter((row) =>
    names.some((name) => valueOf(row, name) !== (row.parts?.[name] ?? '')),
  );

  function save(event: FormEvent) {
    event.preventDefault();
    const results = changed.map((row) => {
      const isEmpty = names.every((name) => !valueOf(row, name));
      return {
        student_id: row.student.id,
        note: row.note,
        parts: isEmpty
          ? null // the result is taken back
          : Object.fromEntries(
              names.map((name) => [name, valueOf(row, name).replace(',', '.')]),
            ),
      };
    });
    void run(
      () =>
        send(
          api.PUT('/exams/{exam_id}/results', {
            params: { path: { exam_id: exam.id } },
            body: { results },
          }),
        ),
      t('exam.saved'),
    );
  }

  const hasLevels = exam.kind === 'cefr';
  return (
    <form onSubmit={save}>
      <Sheet isFlush>
        <ul className="scores" data-parts={names.length}>
          <li className="scores__head" aria-hidden>
            <span />
            <span className="scores__parts">
              {exam.parts.map(({ name, highest }) => (
                <span key={name}>
                  {t(`examPart.${name as 'score'}`)}
                  <small>{t('exam.upTo', { highest: formatNumber(highest) })}</small>
                </span>
              ))}
            </span>
            <span>{names.length > 1 && t('exam.result')}</span>
          </li>
          {exam.rows.map((row) => {
            const isTouched = changed.includes(row);
            const isFilled = names.some((name) => valueOf(row, name));
            return (
              <li key={row.student.id}>
                <Link to={`/students/${row.student.id}?tab=progress`}>{row.student.name}</Link>
                <span className="scores__parts">
                  {exam.parts.map(({ name, highest, step }) => (
                    <label key={name}>
                      <small>{t(`examPart.${name as 'score'}`)}</small>
                      <input
                        type="number"
                        inputMode="decimal"
                        min={0}
                        max={highest}
                        step={step}
                        // Half of an exam is not a result.
                        required={isTouched && isFilled}
                        disabled={!canExamine}
                        aria-label={`${row.student.name}: ${t(`examPart.${name as 'score'}`)}`}
                        value={valueOf(row, name)}
                        onChange={({ target }) =>
                          setTyped((old) => ({
                            ...old,
                            [row.student.id]: { ...old[row.student.id], [name]: target.value },
                          }))
                        }
                      />
                    </label>
                  ))}
                </span>
                <output className="scores__total">
                  {names.length > 1 && !isTouched && row.score !== null && (
                    <>
                      <strong>{row.score}</strong>
                      {hasLevels && <small>{row.level ?? t('exam.noLevel')}</small>}
                    </>
                  )}
                </output>
              </li>
            );
          })}
        </ul>
        {canExamine && changed.length > 0 && (
          <footer className="save-bar">
            <span className="number">{t('homework.changed', { count: changed.length })}</span>
            <Button type="submit" variant="primary" isBusy={isBusy}>
              {t('exam.save')}
            </Button>
          </footer>
        )}
      </Sheet>
    </form>
  );
}
