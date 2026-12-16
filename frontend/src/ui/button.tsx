import type { LucideIcon } from 'lucide-react';
import type { ButtonHTMLAttributes, ReactNode } from 'react';
import { Link } from 'react-router';

type Look = {
  variant?: 'primary' | 'plain' | 'danger' | 'quiet';
  size?: 'small';
  icon?: LucideIcon;
  children?: ReactNode;
};

function className({ variant = 'plain', size }: Look) {
  return `button button--${variant}${size ? ` button--${size}` : ''}`;
}

export function Button({
  variant,
  size,
  icon: Icon,
  isBusy,
  children,
  ...rest
}: Look & { isBusy?: boolean } & ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      type="button"
      {...rest}
      className={className({ variant, size })}
      disabled={rest.disabled || isBusy}
      aria-busy={isBusy || undefined}
    >
      {isBusy ? <span className="spinner" aria-hidden /> : Icon && <Icon aria-hidden />}
      {children}
    </button>
  );
}

export function LinkButton({ to, variant, size, icon: Icon, children }: Look & { to: string }) {
  return (
    <Link to={to} className={className({ variant, size })}>
      {Icon && <Icon aria-hidden />}
      {children}
    </Link>
  );
}

/** A button with a picture only. `label` is for screen readers and the tooltip. */
export function IconButton({
  icon: Icon,
  label,
  ...rest
}: { icon: LucideIcon; label: string } & ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button type="button" {...rest} className="icon-button" aria-label={label} title={label}>
      <Icon aria-hidden />
    </button>
  );
}
