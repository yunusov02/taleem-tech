import { describe, expect, it, vi } from 'vitest';

vi.stubGlobal('localStorage', { getItem: () => null });
const format = await import('./format');

describe('days', () => {
  it('are Tashkent days', () => {
    expect(format.localDay('2026-12-15T19:30:00Z')).toBe('2026-12-16');
    expect(format.formatTime('2026-12-15T19:30:00Z')).toBe('00:30');
    expect(format.instant('2026-12-16', '14:30:00')).toBe('2026-12-16T14:30:00+05:00');
  });
  it('have weeks from Monday and months of any length', () => {
    expect(format.startOfWeek('2026-12-16')).toBe('2026-12-14');
    expect(format.startOfWeek('2026-12-20')).toBe('2026-12-14');
    expect(format.addMonths('2026-12-31', 1)).toBe('2027-01-01');
    expect(format.addMonths('2026-01-31', -1)).toBe('2025-12-01');
  });
});

describe('text', () => {
  it('money, phones and dates', () => {
    expect(format.formatNumber('1250000.00')).toBe('1 250 000');
    expect(format.formatNumber('-600000.50')).toBe('−600 000,5');
    expect(format.formatPhone('+998901234567')).toBe('+998 90 123 45 67');
    expect(format.formatPhone('90 123-45-67')).toBe('+998 90 123 45 67');
    expect(format.formatPhone('+77011234567')).toBe('+77011234567');
    expect(format.formatDate('2026-12-16')).toBe('16.12.2026');
    expect(format.formatDay('2026-12-16')).toBe('Chorshanba, 16-dekabr');
  });
});
