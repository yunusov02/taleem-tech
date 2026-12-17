import { Award, CircleX, Plus, Printer, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { useParams } from 'react-router';
import { $api, api, type Schema } from '@/api/client';
import { useCan } from '@/api/me';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { formatDate, today } from '@/i18n/format';
import { Button, IconButton } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import { Checks, FormBody, orNull, SelectField, TextField, useForm } from '@/ui/form';
import { ask, toast, useAction } from '@/ui/overlays';
import { Facts, Load, Sheet } from '@/ui/page';
import { openPaper } from '@/ui/paper';

type Certificate = Schema['CertificateRead'];
const OTHER = 'other';

export function StudentCertificates({ studentId }: { studentId: string }) {
  const canManage = useCan()('students.manage');
  const { run } = useAction();
  const [isIssuing, setIssuing] = useState(false);
  const query = $api.useQuery('get', '/certificates', {
    params: { query: { student_id: studentId, limit: 100 } },
  });

  async function withdraw({ id, number }: Certificate) {
    const isSure = await ask({
      title: t('certificate.withdrawSure', { number }),
      text: t('certificate.withdrawText'),
      action: t('certificate.withdraw'),
      isDangerous: true,
    });
    const params = { path: { certificate_id: id } };
    if (isSure)
      await run(
        () => send(api.DELETE('/certificates/{certificate_id}', { params })),
        t('certificate.withdrawn'),
      );
  }

  if (!canManage && !query.data?.items.length) return null;
  return (
    <Sheet
      title={t('certificate.many')}
      actions={
        canManage && (
          <Button size="small" icon={Plus} onClick={() => setIssuing(true)}>
            {t('certificate.issue')}
          </Button>
        )
      }
    >
      <Load query={query}>
        {({ items }) =>
          items.length ? (
            <ul className="materials">
              {items.map((row) => (
                <li key={row.id}>
                  <div>
                    <span>{[row.course_name, row.result].filter(Boolean).join(', ')}</span>
                    <small>
                      {t('certificate.number', {
                        number: row.number,
                        day: formatDate(row.issued_on),
                      })}
                    </small>
                  </div>
                  <div className="row-actions">
                    <IconButton
                      icon={Printer}
                      label={t('action.print')}
                      onClick={() => openPaper(`/certificates/${row.id}/file`)}
                    />
                    {canManage && (
                      <IconButton
                        icon={Trash2}
                        label={t('certificate.withdraw')}
                        onClick={() => withdraw(row)}
                      />
                    )}
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">{t('certificate.none')}</p>
          )
        }
      </Load>
      {isIssuing && <IssueDialog studentId={studentId} onClose={() => setIssuing(false)} />}
    </Sheet>
  );
}

function IssueDialog({ studentId, onClose }: { studentId: string; onClose: () => void }) {
  const places = $api.useQuery('get', '/enrollments', {
    params: { query: { student_id: studentId, limit: 100 } },
  }).data?.items;
  const groups = [...new Map((places ?? []).map(({ group }) => [group.id, group])).values()];
  const form = useForm(
    { group_id: '', course_name: '', result: '', issued_on: today() },
    async ({ group_id, course_name, result, issued_on }) => {
      const certificate = await send(
        api.POST('/certificates', {
          body: {
            student_id: studentId,
            group_id: group_id === OTHER ? null : group_id,
            course_name: group_id === OTHER ? course_name : null,
            result: orNull(result),
            issued_on,
          },
        }),
      );
      toast(t('certificate.issued'));
      openPaper(`/certificates/${certificate.id}/file`);
      onClose();
    },
  );
  return (
    <Dialog title={t('certificate.new')} onClose={onClose}>
      <FormBody form={form} action={t('certificate.issue')} onCancel={onClose}>
        <SelectField
          form={form}
          name="group_id"
          label={t('certificate.forWhat')}
          options={[
            ...groups.map(({ id, name }) => ({ value: id, label: name })),
            { value: OTHER, label: t('certificate.other') },
          ]}
        />
        {form.values.group_id === OTHER && (
          <TextField
            form={form}
            name="course_name"
            label={t('certificate.course')}
            maxLength={150}
          />
        )}
        <TextField
          form={form}
          name="result"
          label={t('certificate.result')}
          hint={t('certificate.resultHint')}
          maxLength={100}
          isOptional
        />
        <TextField form={form} name="issued_on" label={t('common.date')} type="date" />
      </FormBody>
    </Dialog>
  );
}

/** At the end of a course: for everybody at once. */
export function GroupCertificatesDialog({
  groupId,
  onClose,
}: {
  groupId: string;
  onClose: () => void;
}) {
  const places = $api.useQuery('get', '/enrollments', {
    params: { query: { group_id: groupId, limit: 100 } },
  });
  const had = $api.useQuery('get', '/certificates', {
    params: { query: { group_id: groupId, limit: 100 } },
  });
  return (
    <Dialog title={t('certificate.many')} onClose={onClose}>
      <Load query={places}>
        {({ items }) => (
          <Load query={had}>
            {({ items: given }) => (
              <ForGroup
                groupId={groupId}
                given={given.map(({ student_id }) => student_id)}
                students={items
                  .filter(({ status }) => status !== 'left' && status !== 'transferred')
                  .map(({ student }) => student)}
                onClose={onClose}
              />
            )}
          </Load>
        )}
      </Load>
    </Dialog>
  );
}

function ForGroup({
  groupId,
  given,
  students,
  onClose,
}: {
  groupId: string;
  given: string[];
  students: { id: string; name: string }[];
  onClose: () => void;
}) {
  const [chosen, setChosen] = useState(() =>
    students.map(({ id }) => id).filter((id) => !given.includes(id)),
  );
  const form = useForm({ result: '', issued_on: today() }, async ({ result, issued_on }) => {
    await send(
      api.POST('/groups/{group_id}/certificates', {
        params: { path: { group_id: groupId } },
        body: { student_ids: chosen, result: orNull(result), issued_on },
      }),
    );
    toast(t('certificate.issuedMany', { count: chosen.length }));
    openPaper(`/groups/${groupId}/certificates`);
    onClose();
  });
  return (
    <>
      {given.length > 0 && (
        <p className="certificates__had">
          {t('certificate.had', { count: given.length })}{' '}
          <button
            type="button"
            className="text-button"
            onClick={() => openPaper(`/groups/${groupId}/certificates`)}
          >
            {t('certificate.printAll')}
          </button>
        </p>
      )}
      <FormBody form={form} action={t('certificate.issue')} onCancel={onClose}>
        <Checks
          label={t('certificate.toWhom')}
          options={students}
          chosen={chosen}
          error={form.wrong('student_ids') && t('coins.chooseSomebody')}
          onChange={setChosen}
        />
        <TextField
          form={form}
          name="result"
          label={t('certificate.result')}
          hint={t('certificate.resultHint')}
          maxLength={100}
          isOptional
        />
        <TextField form={form} name="issued_on" label={t('common.date')} type="date" />
      </FormBody>
    </>
  );
}

// --- for anybody who reads the QR code ------------------------------------

export function CertificatePage() {
  const { id = '' } = useParams();
  const query = $api.useQuery('get', '/certificate-checks/{certificate_id}', {
    params: { path: { certificate_id: id } },
  });
  return (
    <main className="certificate">
      <Load query={query}>
        {(found) => (
          <section data-valid={found.is_valid}>
            {found.is_valid ? <Award aria-hidden /> : <CircleX aria-hidden />}
            <h1>{t(found.is_valid ? 'certificate.valid' : 'certificate.notValid')}</h1>
            <p>{found.centre}</p>
            <Facts
              rows={[
                [t('certificate.owner'), found.student_name],
                [t('certificate.course'), found.course_name],
                [t('certificate.result'), found.result],
                [t('certificate.numberTitle'), found.number],
                [t('certificate.day'), formatDate(found.issued_on)],
              ]}
            />
          </section>
        )}
      </Load>
    </main>
  );
}
