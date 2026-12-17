import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { useEffect, useRef, useState } from 'react';
import { api } from '@/api/client';
import { t } from '@/i18n';
import { Failure, Loading, Segments } from '@/ui/page';
import type { Site } from './kinds';

const WIDTHS = { phone: 390, computer: 1200 } as const;
const PAUSE = 400; // ms after the last letter

function useSettled<Value>(value: Value): Value {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setSettled(value), PAUSE);
    return () => clearTimeout(timer);
  }, [value]);
  return settled;
}

/** The page as it will be, drawn by the server with what is typed now. */
export function Preview({ site }: { site: Site }) {
  const [device, setDevice] = useState<keyof typeof WIDTHS>('phone');
  const draft = useSettled(site);
  const query = useQuery({
    queryKey: ['site preview', draft],
    queryFn: async () => {
      const { data, error } = await api.POST('/site/preview', { body: draft, parseAs: 'text' });
      if (error) throw error;
      return data as string;
    },
    placeholderData: keepPreviousData,
    staleTime: Infinity,
    gcTime: 0,
    retry: false,
  });
  return (
    <section className="site-preview" aria-label={t('site.preview')}>
      <Segments
        label={t('site.preview')}
        value={device}
        options={[
          { value: 'phone', label: t('site.phone') },
          { value: 'computer', label: t('site.computer') },
        ]}
        onChange={setDevice}
      />
      {query.data !== undefined ? (
        <Screen html={query.data} width={WIDTHS[device]} />
      ) : query.error ? (
        <Failure error={query.error} onRetry={() => query.refetch()} />
      ) : (
        <Loading />
      )}
    </section>
  );
}

/**
 * Links and forms of the page do nothing here: the frame may neither open windows nor
 * send forms, and the page has no scripts.
 */
function Screen({ html, width }: { html: string; width: number }) {
  const box = useRef<HTMLDivElement>(null);
  const frame = useRef<HTMLIFrameElement>(null);
  const place = useRef(0);
  const [scale, setScale] = useState(1);

  useEffect(() => {
    if (!box.current) return;
    const watcher = new ResizeObserver(([entry]) => {
      if (entry) setScale(Math.min(1, entry.contentRect.width / width));
    });
    watcher.observe(box.current);
    return () => watcher.disconnect();
  }, [width]);

  // The old page is still in the frame: the new one opens at the same place.
  const [shown, setShown] = useState(html);
  if (shown !== html) {
    place.current = frame.current?.contentWindow?.scrollY ?? 0;
    setShown(html);
  }

  return (
    <div ref={box} className="site-preview__box">
      <iframe
        ref={frame}
        title={t('site.preview')}
        sandbox="allow-same-origin"
        srcDoc={shown.replace('<head>', '<head><base target="_blank">')}
        onLoad={() =>
          frame.current?.contentWindow?.scrollTo({ top: place.current, behavior: 'instant' })
        }
        style={{ width, height: `${100 / scale}%`, scale: String(scale) }}
      />
    </div>
  );
}
