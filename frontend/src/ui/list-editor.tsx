import { ArrowDown, ArrowUp, Plus, X } from 'lucide-react';
import { useRef, type ReactNode } from 'react';
import { t } from '@/i18n';
import { Button, IconButton } from './button';

export type Row = { id: string | null; name: string };

/** An ordered list of names: topics of a course, stages of the board. */
export function ListEditor<R extends Row>({
  rows,
  onChange,
  makeRow,
  itemLabel,
  addLabel,
  maxLength,
  renderExtra,
}: {
  rows: R[];
  onChange: (rows: R[]) => void;
  makeRow: (name: string) => R;
  itemLabel: string;
  addLabel: string;
  maxLength: number;
  renderExtra?: (row: R, change: (changes: Partial<R>) => void) => ReactNode;
}) {
  const list = useRef<HTMLOListElement>(null);

  function focus(index: number) {
    requestAnimationFrame(() => list.current?.querySelectorAll('input')[index]?.focus());
  }

  function change(index: number, changes: Partial<R>) {
    onChange(rows.map((row, place) => (place === index ? { ...row, ...changes } : row)));
  }

  function insert(index: number, names: string[]) {
    onChange([...rows.slice(0, index), ...names.map(makeRow), ...rows.slice(index)]);
    focus(index + names.length - 1);
  }

  function move(index: number, to: number) {
    const next = [...rows];
    const [row] = next.splice(index, 1);
    if (row) next.splice(to, 0, row);
    onChange(next);
  }

  return (
    <div className="list-editor">
      <ol ref={list}>
        {rows.map((row, index) => (
          <li key={row.id ?? `new-${index}`}>
            <span className="number">{index + 1}</span>
            <input
              value={row.name}
              required
              maxLength={maxLength}
              aria-label={`${itemLabel} ${index + 1}`}
              onChange={(event) => change(index, { name: event.target.value } as Partial<R>)}
              onKeyDown={(event) => {
                if (event.key !== 'Enter') return;
                event.preventDefault();
                insert(index + 1, ['']);
              }}
              onPaste={(event) => {
                const lines = event.clipboardData
                  .getData('text')
                  .split(/\r?\n/)
                  .map((line) => line.trim().slice(0, maxLength))
                  .filter(Boolean);
                if (lines.length < 2) return;
                event.preventDefault();
                const isEmpty = row.name === '' && row.id === null;
                const before = isEmpty ? rows.slice(0, index) : rows.slice(0, index + 1);
                onChange([...before, ...lines.map(makeRow), ...rows.slice(index + 1)]);
                focus(before.length + lines.length - 1);
              }}
            />
            {renderExtra?.(row, (changes) => change(index, changes))}
            <IconButton
              icon={ArrowUp}
              label={t('list.up')}
              disabled={index === 0}
              onClick={() => move(index, index - 1)}
            />
            <IconButton
              icon={ArrowDown}
              label={t('list.down')}
              disabled={index === rows.length - 1}
              onClick={() => move(index, index + 1)}
            />
            <IconButton
              icon={X}
              label={t('list.remove')}
              onClick={() => onChange(rows.filter((_, place) => place !== index))}
            />
          </li>
        ))}
      </ol>
      <Button size="small" icon={Plus} onClick={() => insert(rows.length, [''])}>
        {addLabel}
      </Button>
    </div>
  );
}
