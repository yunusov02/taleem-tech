import type { Colour } from '@/api/brand';
import { t } from '@/i18n';

const COLOURS: Colour[] = ['blue', 'green', 'violet', 'orange', 'red', 'ink'];

export function Swatches({
  label,
  hint,
  value,
  onChange,
}: {
  label: string;
  hint?: string;
  value: Colour;
  onChange: (colour: Colour) => void;
}) {
  return (
    <fieldset className="field">
      <legend>{label}</legend>
      <div className="swatches">
        {COLOURS.map((colour) => (
          <label key={colour} title={t(`siteColour.${colour}`)}>
            <input
              type="radio"
              name="colour"
              aria-label={t(`siteColour.${colour}`)}
              checked={value === colour}
              onChange={() => onChange(colour)}
            />
            <span data-colour={colour} />
          </label>
        ))}
      </div>
      {hint && <p className="field__hint">{hint}</p>}
    </fieldset>
  );
}
