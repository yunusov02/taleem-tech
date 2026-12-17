import { keepPreviousData } from '@tanstack/react-query';
import { useState } from 'react';
import { Link } from 'react-router';
import { $api, type Schema } from '@/api/client';
import { useCan } from '@/api/me';
import { t } from '@/i18n';
import { formatMoment, formatPhone } from '@/i18n/format';
import { Dialog } from '@/ui/dialog';
import {
  Chip,
  Empty,
  Facts,
  FilterSelect,
  Load,
  Page,
  Pager,
  SearchBox,
  Sheet,
  useFilters,
  type Tone,
} from '@/ui/page';
import { Table } from '@/ui/table';

type Message = Schema['MessageRead'];
type Kind = Schema['MessageKind'];
type Status = Schema['MessageStatus'];

export const KINDS: Kind[] = [
  'absence',
  'debt',
  'instalment',
  'instalment_late',
  'frozen',
  'arrived',
  'lesson_moved',
  'lesson_cancelled',
  'trial',
  'unmarked',
  'new_lead',
  'missed_call',
  'new_candidate',
  'document_ends',
  'leave_asked',
  'leave_answered',
  'daily_report',
];
/** They go to those who work in the centre, never by SMS. */
export const FOR_STAFF: Kind[] = KINDS.slice(KINDS.indexOf('unmarked'));
const TONES: Record<Status, Tone> = {
  pending: 'info',
  sent: 'good',
  unreachable: 'warn',
  expired: 'off',
  failed: 'bad',
};

export function MessagesPage() {
  const filters = useFilters();
  return (
    <Page title={t('menu.messages')}>
      <div className="filters">
        <SearchBox
          value={filters.get('q')}
          label={t('messages.find')}
          onChange={(q) => filters.set({ q })}
        />
        <FilterSelect
          label={t('messages.kind')}
          value={filters.get('kind')}
          options={KINDS.map((value) => ({ value, label: t(`messageKind.${value}`) }))}
          onChange={(kind) => filters.set({ kind })}
        />
        <FilterSelect
          label={t('messages.status')}
          value={filters.get('status')}
          options={(Object.keys(TONES) as Status[]).map((value) => ({
            value,
            label: t(`messageStatus.${value}`),
          }))}
          onChange={(status) => filters.set({ status })}
        />
      </div>
      <Sheet isFlush>
        <MessageList />
      </Sheet>
    </Page>
  );
}

/** Of everybody, or of one student. */
export function MessageList({ studentId }: { studentId?: string }) {
  const filters = useFilters();
  const [opened, setOpened] = useState<Message | null>(null);
  const query = $api.useQuery(
    'get',
    '/messages',
    {
      params: {
        query: {
          student_id: studentId,
          q: filters.sent('q'),
          kind: filters.sent<Kind>('kind'),
          status: filters.sent<Status>('status'),
          ...filters.paging,
        },
      },
    },
    { placeholderData: keepPreviousData },
  );
  return (
    <Load query={query}>
      {({ items, total }) =>
        items.length ? (
          <>
            <Table
              rows={items}
              rowKey={(row) => row.id}
              onOpen={setOpened}
              columns={[
                studentId
                  ? { title: t('messages.kind'), cell: (row) => t(`messageKind.${row.kind}`) }
                  : {
                      title: t('messages.to'),
                      cell: (row) => row.student?.name ?? t('lead.one'),
                    },
                // The student and a parent hear the same: the number tells them apart.
                {
                  title: t('messages.phone'),
                  cell: (row) => <span className="number">{formatPhone(row.phone_number)}</span>,
                },
                { title: t('common.time'), cell: (row) => formatMoment(momentOf(row)) },
                ...(studentId
                  ? []
                  : [
                      {
                        title: t('messages.kind'),
                        cell: (row: Message) => t(`messageKind.${row.kind}`),
                      },
                    ]),
                {
                  title: t('messages.status'),
                  cell: (row) => (
                    <Chip tone={TONES[row.status]}>{t(`messageStatus.${row.status}`)}</Chip>
                  ),
                },
              ]}
            />
            <Pager total={total} filters={filters} />
            {opened && <MessageDialog message={opened} onClose={() => setOpened(null)} />}
          </>
        ) : (
          <Empty text={t('messages.empty')} />
        )
      }
    </Load>
  );
}

function momentOf({ status, sent_at, send_after, created_at }: Message): string {
  return sent_at ?? (status === 'pending' ? send_after : created_at);
}

function MessageDialog({ message, onClose }: { message: Message; onClose: () => void }) {
  const can = useCan();
  const { student, lead_id, status } = message;
  return (
    <Dialog title={t(`messageKind.${message.kind}`)} onClose={onClose}>
      <p className="message-text">{message.text}</p>
      {status === 'unreachable' && <p className="muted">{t('messages.unreachableHint')}</p>}
      <Facts
        rows={[
          [
            t('messages.status'),
            <Chip tone={TONES[status]} key="status">
              {t(`messageStatus.${status}`)}
            </Chip>,
          ],
          [
            status === 'pending' ? t('messages.planned') : t('common.time'),
            formatMoment(momentOf(message)),
          ],
          [t('messages.channel'), message.channel && t(`messageChannel.${message.channel}`)],
          [t('messages.phone'), formatPhone(message.phone_number)],
          [
            t('payment.student'),
            student &&
              (can('students.read') ? (
                <Link to={`/students/${student.id}`}>{student.name}</Link>
              ) : (
                student.name
              )),
          ],
          [
            t('lead.one'),
            lead_id && <Link to={`/leads/${lead_id}`}>{formatPhone(message.phone_number)}</Link>,
          ],
          [t('messages.error'), message.error],
        ]}
      />
    </Dialog>
  );
}
