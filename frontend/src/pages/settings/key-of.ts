/** A name of the field for the API and for Excel: "Ota-onasi ishi" is `ota_onasi_ishi`. */
export function keyOf(label: string, taken: string[]): string {
  const words = label
    .toLowerCase()
    .replace(/['ʻʼ‘’`]/g, '')
    .replace(/[^a-z0-9]+/g, '_')
    .replace(/^[^a-z]+|_+$/g, '')
    .slice(0, 40);
  const base = words || 'field'; // a label in Cyrillic
  for (let number = 1; ; number += 1) {
    const key = number === 1 ? base : `${base}_${number}`;
    if (!taken.includes(key)) return key;
  }
}
