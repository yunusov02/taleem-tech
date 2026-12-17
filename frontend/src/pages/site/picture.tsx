import { ImageUp, Trash2 } from 'lucide-react';
import { useRef } from 'react';
import { api } from '@/api/client';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { Button, IconButton } from '@/ui/button';
import { toast, useAction } from '@/ui/overlays';
import { asFile, makeFit } from '@/ui/picture';

/** The picture is sent at once, and stays on the page when the page is saved. */
export function SitePicture({
  id,
  limits,
  onChange,
}: {
  id: string | null | undefined;
  limits: { width: number; height: number };
  onChange: (id: string | null) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const { run, isBusy } = useAction();

  async function upload(file: File) {
    let picture: Blob;
    try {
      picture = await makeFit(file, limits);
    } catch {
      toast(t('error.not_a_picture'), true);
      return;
    }
    await run(async () => {
      const added = await send(api.POST('/site/pictures', asFile(picture)));
      onChange(added.id);
    });
  }

  return (
    <div className="site-picture">
      {id && <img src={`/api/v1/site-pictures/${id}`} alt="" />}
      <Button
        size="small"
        icon={ImageUp}
        isBusy={isBusy}
        onClick={() => input.current?.click()}
      >
        {t(id ? 'site.replacePicture' : 'site.addPicture')}
      </Button>
      {id && (
        <IconButton
          icon={Trash2}
          label={t('site.removePicture')}
          onClick={() => onChange(null)}
        />
      )}
      <input
        ref={input}
        type="file"
        hidden
        aria-label={t('site.addPicture')}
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
