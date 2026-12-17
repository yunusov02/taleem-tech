import { useMemo } from 'react';
import { Link } from 'react-router';
import { readMarkdown, type Block, type Span } from './markdown';

/** What the AI has written. See markdown.ts for what it may contain. */
export function Answer({ text }: { text: string }) {
  const blocks = useMemo(() => readMarkdown(text), [text]);
  return (
    <div className="answer">
      {blocks.map((block, index) => (
        <BlockView key={index} block={block} />
      ))}
    </div>
  );
}

function BlockView({ block }: { block: Block }) {
  if (block.kind === 'paragraph')
    return (
      <p>
        {block.lines.map((line, index) => (
          <span key={index}>
            {index > 0 && <br />}
            <Spans spans={line} />
          </span>
        ))}
      </p>
    );
  if (block.kind === 'list') {
    const List = block.isNumbered ? 'ol' : 'ul';
    return (
      <List>
        {block.items.map((item, index) => (
          <li key={index}>
            <Spans spans={item} />
          </li>
        ))}
      </List>
    );
  }
  return (
    <div className="answer__table">
      <table>
        <thead>
          <tr>
            {block.head.map((cell, index) => (
              <th key={index} className={isNumeric(block.rows, index) ? 'number' : undefined}>
                <Spans spans={cell} />
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {block.rows.map((row, index) => (
            <tr key={index}>
              {row.map((cell, column) => (
                <td key={column} className={isNumber(cell) ? 'number' : undefined}>
                  <Spans spans={cell} />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** The title of a column stands where its numbers stand. */
const isNumeric = (rows: Span[][][], column: number) =>
  rows.length > 0 && rows.every((row) => isNumber(row[column] ?? []));

const isNumber = (cell: Span[]) =>
  /^[−-]?\d[\d\s.,%]*(so'm|сум)?$/.test(cell.map(({ text }) => text).join(''));

function Spans({ spans }: { spans: Span[] }) {
  return spans.map((span, index) => {
    if (span.kind === 'bold') return <strong key={index}>{span.text}</strong>;
    if (span.kind === 'link')
      return (
        <Link key={index} to={span.to}>
          {span.text}
        </Link>
      );
    return <span key={index}>{span.text}</span>;
  });
}
