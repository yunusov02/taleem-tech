/** Points of a line for `<polyline>`, in a box of 100 × 100 with zero at the bottom. */
export function pointsOf(values: number[], days: number, top: number): string {
  return values
    .map((value, index) => `${placeOf(index, days)},${round(100 - (value / top) * 100)}`)
    .join(' ');
}

/** Where a day stands from left to right, in percent. */
export function placeOf(index: number, days: number): number {
  return days > 1 ? round((index / (days - 1)) * 100) : 0;
}

/** Whole percent of change. `null`: there was nothing to compare with. */
export function changeOf(now: number, before: number): number | null {
  return before > 0 ? Math.round(((now - before) / before) * 100) : null;
}

function round(value: number): number {
  return Math.round(value * 100) / 100;
}
