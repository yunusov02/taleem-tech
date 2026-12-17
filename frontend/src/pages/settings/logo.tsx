import { ImageUp, Trash2 } from 'lucide-react';
import { useRef } from 'react';
import { api } from '@/api/client';
import { useMe } from '@/api/me';
import { ME, queryClient, send } from '@/api/query';
import { t } from '@/i18n';
import { Brand } from '@/pages/layout/brand';
import { Button } from '@/ui/button';
import { toast, useAction } from '@/ui/overlays';

/** Twice as high as it is shown, for sharp screens. */
const HEIGHT = 128;
const WIDTH = HEIGHT * 3;

/** A photo of ten megabytes becomes a small picture before it is sent. */
async function makeSmall(file: File): Promise<Blob> {
  const url = URL.createObjectURL(file);
  try {
    const image = new Image();
    image.src = url;
    await image.decode();
    const scale = Math.min(HEIGHT / image.naturalHeight, WIDTH / image.naturalWidth, 1);
    const canvas = document.createElement('canvas');
    canvas.width = Math.max(1, Math.round(image.naturalWidth * scale));
    canvas.height = Math.max(1, Math.round(image.naturalHeight * scale));
    canvas.getContext('2d')?.drawImage(image, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise<Blob | null>((done) => canvas.toBlob(done, 'image/png'));
    if (!blob) throw new Error('The browser could not draw the picture');
    return blob;
  } finally {
    URL.revokeObjectURL(url);
  }
}

export function LogoForm() {
  const { centre } = useMe();
  const { run, isBusy } = useAction();
  const input = useRef<HTMLInputElement>(null);
  const refresh = () => queryClient.invalidateQueries({ queryKey: ME });

  async function upload(file: File) {
    let picture: Blob;
    try {
      picture = await makeSmall(file);
    } catch {
      toast(t('error.not_a_picture'), true);
      return;
    }
    await run(async () => {
      await send(
        api.PUT('/centre/logo', {
          body: { file: '' },
          bodySerializer: () => {
            const form = new FormData();
            form.append('file', picture, 'logo.png');
            return form;
          },
        }),
      );
      await refresh();
    }, t('logo.saved'));
  }

  async function remove() {
    await run(async () => {
      await send(api.DELETE('/centre/logo'));
      await refresh();
    }, t('logo.removed'));
  }

  return (
    <div className="logo-form">
      <div className="logo-form__preview">
        <Brand centre={centre} />
      </div>
      <p className="muted">{t('logo.hint')}</p>
      <div className="form-actions">
        <Button icon={ImageUp} isBusy={isBusy} onClick={() => input.current?.click()}>
          {t(centre.logo_url ? 'logo.replace' : 'logo.upload')}
        </Button>
        {centre.logo_url && (
          <Button variant="quiet" icon={Trash2} disabled={isBusy} onClick={remove}>
            {t('logo.remove')}
          </Button>
        )}
      </div>
      <input
        ref={input}
        type="file"
        hidden
        aria-label={t('logo.upload')}
        accept="image/*"
        onChange={(event) => {
          const file = event.target.files?.[0];
          event.target.value = ''; // the same file may be chosen again
          if (file) void upload(file);
        }}
      />
    </div>
  );
}
