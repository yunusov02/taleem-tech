import { brand } from '@/api/brand';

/** Where there is no logo: our letter, and at the own address of a centre theirs. */
export function Mark({ className = '' }: { className?: string }) {
  const own = brand();
  return (
    <span
      className={`logo__mark ${className}`}
      data-own={own !== null || undefined}
      aria-hidden
    >
      {own?.name.trim().charAt(0).toUpperCase() || 'T'}
    </span>
  );
}

export function Logo() {
  const own = brand();
  return (
    <span className="logo" data-own={own !== null || undefined}>
      {own?.logo_url ? <img className="brand__logo" src={own.logo_url} alt="" /> : <Mark />}
      {own?.name ?? 'Tizm'}
    </span>
  );
}
