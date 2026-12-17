/** What somebody has written: plain words, and the addresses among them. */
export type Piece = { text: string; href?: string; isOurs?: boolean };

// A full stop or a bracket after an address does not belong to it.
const ADDRESS = /https?:\/\/[^\s<>"']*[^\s<>"'.,;:!?)\]}]/gi;

export function piecesOf(text: string, origin = location.origin): Piece[] {
  const pieces: Piece[] = [];
  let end = 0;
  for (const { 0: found, index } of text.matchAll(ADDRESS)) {
    if (index > end) pieces.push({ text: text.slice(end, index) });
    const isOurs = found === origin || found.startsWith(`${origin}/`);
    pieces.push({
      text: found,
      href: isOurs ? found.slice(origin.length) || '/' : found,
      isOurs,
    });
    end = index + found.length;
  }
  if (end < text.length) pieces.push({ text: text.slice(end) });
  return pieces;
}

type Numbered = { number: number };

/**
 * The server sends the last messages every time. The earlier ones that have been read
 * stay, unless something is missing between them and the new ones.
 */
export function joined<Message extends Numbered>(
  known: Message[],
  fresh: Message[],
): Message[] {
  const first = fresh[0];
  if (!first) return known;
  const before = known.filter(({ number }) => number < first.number);
  const last = before.at(-1);
  return last && last.number + 1 < first.number ? fresh : [...before, ...fresh];
}
