import type { ReactNode } from 'react';

/** One number that matters, with what it means below. */
export function Figure({
  name,
  value,
  note,
}: {
  name: string;
  value: ReactNode;
  note?: ReactNode;
}) {
  return (
    <div className="numbers__item">
      <span>{name}</span>
      <strong>{value ?? '–'}</strong>
      {note && <small>{note}</small>}
    </div>
  );
}
