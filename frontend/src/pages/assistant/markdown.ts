/**
 * The few signs an answer of the AI may have: paragraphs, lists, tables, bold and links
 * to pages of Tizm. Anything else stays the text it is. Nothing is ever put into the page
 * as HTML, and no address outside of Tizm becomes a link or a picture: a name somebody
 * has typed in must not be able to send data away.
 */
export type Span =
  | { kind: 'text'; text: string }
  | { kind: 'bold'; text: string }
  | { kind: 'link'; text: string; to: string };

export type Block =
  | { kind: 'paragraph'; lines: Span[][] }
  | { kind: 'list'; isNumbered: boolean; items: Span[][] }
  | { kind: 'table'; head: Span[][]; rows: Span[][][] };

const SPAN = /\*\*(.+?)\*\*|\[([^\]]+)\]\(([^)\s]+)\)/g;
const ITEM = /^\s*(?:[-*•]|(\d+)[.)])\s+(.*)$/;
const RULE = /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/;

export function readSpans(text: string): Span[] {
  const spans: Span[] = [];
  let end = 0;
  const plain = (until: number) => {
    if (until > end) spans.push({ kind: 'text', text: text.slice(end, until) });
  };
  for (const found of text.matchAll(SPAN)) {
    const [whole, bold, label, address] = found;
    plain(found.index);
    end = found.index + whole.length;
    if (bold !== undefined) spans.push({ kind: 'bold', text: bold });
    else if (isPage(address!)) spans.push({ kind: 'link', text: label!, to: address! });
    else spans.push({ kind: 'text', text: label! });
  }
  plain(text.length);
  return spans;
}

/** `/debtors`, but not `//other.site` and not `/\other.site`, which browsers read alike. */
function isPage(address: string): boolean {
  return /^\/[a-z][\w\-/?=&.%]*$/i.test(address);
}

function cells(line: string): Span[][] {
  return line
    .trim()
    .replace(/^\||\|$/g, '')
    .split('|')
    .map((cell) => readSpans(cell.trim()));
}

export function readMarkdown(text: string): Block[] {
  // "1 250 000 so'm" stays on one line.
  const whole = text.replace(/(?<=\d) (?=\d{3}(?!\d))|(?<=\d) (?=so'm)/g, '\u00a0');
  const lines = whole.replaceAll('\r', '').split('\n');
  const blocks: Block[] = [];
  let isNew = true; // an empty line has ended the block before
  for (let i = 0; i < lines.length; i += 1) {
    const line = lines[i]!;
    const last = blocks.at(-1);
    if (!line.trim()) {
      isNew = true;
      continue;
    }
    if (line.includes('|') && RULE.test(lines[i + 1] ?? '') && lines[i + 1]!.includes('-')) {
      const head = cells(line);
      const rows: Span[][][] = [];
      i += 1;
      while (lines[i + 1]?.includes('|')) {
        i += 1;
        const row = cells(lines[i]!).slice(0, head.length);
        while (row.length < head.length) row.push([]);
        rows.push(row);
      }
      blocks.push({ kind: 'table', head, rows });
      isNew = true;
      continue;
    }
    const item = ITEM.exec(line);
    if (item) {
      const isNumbered = item[1] !== undefined;
      const spans = readSpans(item[2]!);
      // Also after an empty line: the AI likes air between the items.
      if (last?.kind === 'list' && last.isNumbered === isNumbered) last.items.push(spans);
      else blocks.push({ kind: 'list', isNumbered, items: [spans] });
      isNew = false;
      continue;
    }
    // A heading is only a bold line here.
    const heading = /^\s*#{1,6}\s+(.*)$/.exec(line);
    const spans: Span[] = heading
      ? [{ kind: 'bold', text: heading[1]!.replaceAll('**', '') }]
      : readSpans(line.trim());
    if (last?.kind === 'paragraph' && !isNew) last.lines.push(spans);
    else if (last?.kind === 'list' && !isNew)
      last.items.at(-1)!.push({ kind: 'text', text: ' ' }, ...spans);
    else blocks.push({ kind: 'paragraph', lines: [spans] });
    isNew = Boolean(heading);
  }
  return blocks;
}
