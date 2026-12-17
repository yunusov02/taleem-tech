import { Printer, type LucideIcon } from 'lucide-react';
import { fileLanguage } from '@/i18n';

/** The address of a PDF. It opens in another tab: from there it is printed or saved. */
export function paperUrl(path: string, query: Record<string, string> = {}): string {
  return `/api/v1${path}?${new URLSearchParams({ ...query, language: fileLanguage })}`;
}

export function openPaper(path: string): void {
  window.open(paperUrl(path), '_blank', 'noreferrer');
}

export function PaperButton({
  href,
  label,
  icon: Icon = Printer,
}: {
  href: string;
  label: string;
  icon?: LucideIcon;
}) {
  return (
    <a className="button button--plain" href={href} target="_blank" rel="noreferrer">
      <Icon aria-hidden />
      {label}
    </a>
  );
}
