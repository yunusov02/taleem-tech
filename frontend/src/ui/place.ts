import { t } from '@/i18n';

export type Place = { latitude: number; longitude: number };

/** Uzbekistan, until something better is known. */
export const COUNTRY: Place = { latitude: 41.3, longitude: 65.5 };

/**
 * "41.3111, 69.2797", as people copy it from Google or Yandex Maps and from Telegram.
 * `null`: this is not a place on the Earth.
 */
export function parsePlace(text: string): Place | null {
  const parts = text.trim().split(/\s*[,;\s]\s*/);
  if (parts.length !== 2 || !parts.every((part) => /^-?\d{1,3}(\.\d+)?$/.test(part)))
    return null;
  const [latitude = NaN, longitude = NaN] = parts.map(Number);
  if (Math.abs(latitude) > 90 || Math.abs(longitude) > 180) return null;
  return { latitude, longitude };
}

/** A metre is precise enough. */
export function placeText({ latitude, longitude }: Place): string {
  return `${latitude.toFixed(5)}, ${longitude.toFixed(5)}`;
}

export function placeOf(row: {
  latitude: number | null;
  longitude: number | null;
}): Place | null {
  return row.latitude === null || row.longitude === null
    ? null
    : { latitude: row.latitude, longitude: row.longitude };
}

/** Where the device is now. Asked only after a button has been pressed. */
export function locate(): Promise<Place> {
  return new Promise((resolve, reject) => {
    if (!('geolocation' in navigator)) {
      reject(new Error(t('place.cannotLocate')));
      return;
    }
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => resolve({ latitude: coords.latitude, longitude: coords.longitude }),
      () => reject(new Error(t('place.cannotLocate'))),
      { enableHighAccuracy: true, timeout: 15_000 },
    );
  });
}
