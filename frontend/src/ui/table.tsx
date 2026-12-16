import type { MouseEvent, ReactNode } from 'react';
import { Link, useNavigate } from 'react-router';

export type Column<Row> = {
  title: string;
  cell: (row: Row) => ReactNode;
  isNumber?: boolean;
  /** On a phone a row is a card: there the less important columns are left out. */
  isWideOnly?: boolean;
};

/** The first column names the row, and is a link when the row has a page. */
export function Table<Row>({
  rows,
  columns,
  rowKey,
  to,
  onOpen,
}: {
  rows: Row[];
  columns: Column<Row>[];
  rowKey: (row: Row) => string;
  to?: (row: Row) => string;
  onOpen?: (row: Row) => void;
}) {
  const navigate = useNavigate();

  function open(event: MouseEvent, row: Row) {
    const target = event.target as HTMLElement;
    if (target.closest('a, button, input, select, label')) return;
    if (getSelection()?.toString()) return; // a phone number is being copied
    if (to) navigate(to(row));
    else onOpen?.(row);
  }

  function first(row: Row, content: ReactNode) {
    if (to) return <Link to={to(row)}>{content}</Link>;
    if (onOpen)
      return (
        <button type="button" className="table__open" onClick={() => onOpen(row)}>
          {content}
        </button>
      );
    return content;
  }

  return (
    <table className="table" data-opens={to || onOpen ? true : undefined}>
      <thead>
        <tr>
          {columns.map(({ title, isNumber }) => (
            <th key={title} scope="col" className={isNumber ? 'number' : undefined}>
              {title}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={rowKey(row)} onClick={(event) => open(event, row)}>
            {columns.map(({ title, cell, isNumber, isWideOnly }, index) => (
              <td
                key={title}
                data-title={title}
                className={[isNumber && 'number', isWideOnly && 'wide-only']
                  .filter(Boolean)
                  .join(' ')}
              >
                {index ? cell(row) : first(row, cell(row))}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
