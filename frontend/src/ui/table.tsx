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
  // On a phone the first number stands next to the name, the rest is in two columns.
  const lead = columns.find(({ isNumber, isWideOnly }) => isNumber && !isWideOnly);
  const rest = columns.slice(1).filter((column) => column !== lead && !column.isWideOnly);

  function classOf(column: Column<Row>): string {
    return [
      column.isNumber && 'number',
      column.isWideOnly && 'wide-only',
      column === lead && 'table__lead',
      rest.indexOf(column) % 2 === 1 && 'table__end',
    ]
      .filter(Boolean)
      .join(' ');
  }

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
    <div className="table-box">
      <table
        className="table"
        data-opens={to || onOpen ? true : undefined}
        data-lead={lead ? true : undefined}
      >
        <thead>
          <tr>
            {columns.map((column) => (
              <th key={column.title} scope="col" className={classOf(column)}>
                {column.title}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={rowKey(row)} onClick={(event) => open(event, row)}>
              {columns.map((column, index) => (
                <td key={column.title} className={classOf(column)}>
                  {index ? column.cell(row) : first(row, column.cell(row))}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
