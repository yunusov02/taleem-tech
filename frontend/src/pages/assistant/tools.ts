import { t, type Key } from '@/i18n';
import { uz } from '@/i18n/uz';

/** What the AI has read, in words. Each one once. */
export function toolNames(tools: string[]): string[] {
  const names = tools.map((tool) => {
    const key = `tool.${tool}`;
    return key in uz ? t(key as Key) : tool;
  });
  return [...new Set(names)];
}
