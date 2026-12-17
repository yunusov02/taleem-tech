import { Copy } from 'lucide-react';
import { t } from '@/i18n';
import { Button } from './button';
import { Field } from './form';
import { toast } from './overlays';

/** A link that is given to others. */
export function LinkLine({ label, link }: { label: string; link: string }) {
  async function copy() {
    try {
      await navigator.clipboard.writeText(link);
      toast(t('campaign.copied'));
    } catch {
      toast(t('campaign.copyFailed'), true); // the browser has not allowed it
    }
  }
  return (
    <Field label={label}>
      {(attributes) => (
        <div className="link-line">
          <input
            {...attributes}
            readOnly
            value={link}
            onFocus={({ target }) => target.select()}
          />
          <Button icon={Copy} onClick={copy}>
            {t('campaign.copy')}
          </Button>
        </div>
      )}
    </Field>
  );
}
