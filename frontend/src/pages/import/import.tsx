import { Download, FileSpreadsheet, TriangleAlert } from 'lucide-react';
import { useState } from 'react';
import { api, type Schema } from '@/api/client';
import { useCan } from '@/api/me';
import { problem, rowProblem } from '@/api/problem';
import { send } from '@/api/query';
import { language, t, type Key } from '@/i18n';
import { formatMoney } from '@/i18n/format';
import { Button, LinkButton } from '@/ui/button';
import { toast } from '@/ui/overlays';
import { Facts, Page, Segments, Sheet, useFilters } from '@/ui/page';
import { Table } from '@/ui/table';
import { KINDS, type Kind } from './kinds';

type Result = Schema['ImportResult'];

// The templates are in Latin letters; what is written in them may be in any.
const LANGUAGE = language === 'ru' ? 'ru' : 'uz';

export function ImportPage() {
  const filters = useFilters();
  const can = useCan();
  const kinds = KINDS.filter(({ needs }) => can(needs));
  const shown = kinds.find(({ kind }) => kind === filters.get('kind')) ?? kinds[0];
  return (
    <Page title={t('menu.import')}>
      <div className="filters">
        <Segments
          label={t('import.kind')}
          value={shown?.kind ?? ''}
          options={kinds.map(({ kind }) => ({ value: kind, label: t(`import.${kind}`) }))}
          onChange={(kind) => filters.set({ kind })}
        />
      </div>
      {shown && <Import key={shown.kind} kind={shown.kind} to={shown.to} />}
    </Page>
  );
}

function Import({ kind, to }: { kind: Kind; to: string }) {
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<Result | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const [isBusy, setBusy] = useState(false);

  async function upload(chosen: File, isCheck: boolean) {
    setBusy(true);
    setFailure(null);
    try {
      const request = api.POST('/imports', {
        params: { query: { kind, check_only: isCheck, language: LANGUAGE } },
        body: { file: '' },
        bodySerializer: () => {
          const form = new FormData();
          form.append('file', chosen);
          return form;
        },
      });
      const answer = await send(request);
      setResult(answer);
      if (answer.created) toast(t('import.loaded', { count: answer.created }));
    } catch (error) {
      setFailure(problem(error));
    } finally {
      setBusy(false);
    }
  }

  async function choose(chosen: File | undefined) {
    if (!chosen) return;
    // A copy: the browser refuses to send a file that has been saved again since.
    const copy = new File([await chosen.arrayBuffer()], chosen.name);
    setFile(copy);
    setResult(null);
    await upload(copy, true);
  }

  const query = new URLSearchParams({ kind, language: LANGUAGE });
  return (
    <div className="import">
      <p className="muted">{t(`import.about.${kind}`)}</p>
      <Sheet>
        <ol className="steps">
          <li>
            <h2>{t('import.fill')}</h2>
            <p className="muted">{t('import.fillText')}</p>
            <a
              className="button button--plain"
              href={`/api/v1/imports/template?${query}`}
              download
            >
              <Download aria-hidden />
              {t('import.template')}
            </a>
          </li>
          <li>
            <h2>{t('import.choose')}</h2>
            <p className="muted">{t('import.chooseText')}</p>
            <label className="drop" data-busy={isBusy || undefined}>
              {isBusy ? <span className="spinner" aria-hidden /> : <FileSpreadsheet aria-hidden />}
              <strong>{file?.name ?? t('import.drop')}</strong>
              {file && <small>{isBusy ? t('import.checking') : t('import.another')}</small>}
              <input
                type="file"
                aria-label={t('import.file')}
                accept=".xlsx"
                disabled={isBusy}
                onChange={(event) => {
                  void choose(event.target.files?.[0]);
                  event.target.value = ''; // the corrected file has the same name
                }}
              />
            </label>
          </li>
        </ol>
        {failure && (
          <p className="form-error" role="alert">
            {failure}
          </p>
        )}
      </Sheet>
      {result && file && (
        <div role="status">
          {result.errors_total ? (
            <Errors result={result} />
          ) : (
            <Ready
              result={result}
              to={to}
              isBusy={isBusy}
              onLoad={() => upload(file, false)}
            />
          )}
        </div>
      )}
    </div>
  );
}

function Ignored({ columns }: { columns: string[] }) {
  if (!columns.length) return null;
  return (
    <p className="warning">
      <TriangleAlert aria-hidden />
      {t('import.ignored', { columns: columns.join(', ') })}
    </p>
  );
}

function Ready({
  result,
  to,
  isBusy,
  onLoad,
}: {
  result: Result;
  to: string;
  isBusy: boolean;
  onLoad: () => void;
}) {
  const isLoaded = result.created > 0;
  const sums = Object.entries(result.sums ?? {}).filter(([, sum]) => Number(sum));
  return (
    <Sheet
      title={t(isLoaded ? 'import.loaded' : 'import.ready', { count: result.total })}
    >
      <div className="import__ready">
        {sums.length > 0 && (
          <Facts
            rows={sums.map(([name, sum]) => [t(`import.sum.${name}` as Key), formatMoney(sum)])}
          />
        )}
        {!isLoaded && <Ignored columns={result.ignored_columns} />}
        {isLoaded ? (
          <LinkButton to={to} variant="primary">
            {t('import.open')}
          </LinkButton>
        ) : (
          <Button variant="primary" isBusy={isBusy} onClick={onLoad}>
            {t('import.load')}
          </Button>
        )}
      </div>
    </Sheet>
  );
}

function Errors({ result }: { result: Result }) {
  const { errors, errors_total: count } = result;
  return (
    <Sheet title={t('import.wrong', { count })} isFlush>
      <div className="import__note">
        <p>
          {t('import.wrongText')}
          {errors.length < count && ` ${t('import.shown', { count: errors.length })}`}
        </p>
        <Ignored columns={result.ignored_columns} />
      </div>
      <Table
        rows={errors}
        rowKey={(row) => `${row.row} ${row.column}`}
        columns={[
          { title: t('import.row'), cell: ({ row }) => t('import.rowNumber', { row }) },
          { title: t('import.column'), cell: (row) => row.column ?? t('import.wholeRow') },
          { title: t('import.value'), cell: (row) => row.value },
          { title: t('import.problem'), cell: rowProblem },
        ]}
      />
    </Sheet>
  );
}
