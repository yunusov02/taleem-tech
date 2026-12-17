import { LocateFixed } from 'lucide-react';
import { lazy, Suspense, useMemo, useState, type ComponentProps, type ReactNode } from 'react';
import { t } from '@/i18n';
import { Button } from './button';
import { Field, type Form, type Text } from './form';
import { toast } from './overlays';
import { locate, parsePlace, placeText, type Place } from './place';

// The map is bigger than most pages: it is loaded when somebody needs it.
const Loaded = lazy(async () => ({ default: (await import('./map')).PlaceMap }));

export function PlaceMap(props: ComponentProps<typeof Loaded>) {
  return (
    <Suspense fallback={<div className="map" aria-busy />}>
      <Loaded {...props} />
    </Suspense>
  );
}

export function LocateButton({ onFound }: { onFound: (place: Place) => void }) {
  const [isBusy, setBusy] = useState(false);
  return (
    <Button
      size="small"
      icon={LocateFixed}
      isBusy={isBusy}
      onClick={async () => {
        setBusy(true);
        try {
          onFound(await locate());
        } catch (error) {
          toast((error as Error).message, true);
        } finally {
          setBusy(false);
        }
      }}
    >
      {t('place.here')}
    </Button>
  );
}

/** A point is typed, pasted or pressed on the map. The value is "41.31, 69.28". */
export function PlaceField<Values extends object>({
  form,
  name,
  label,
  hint,
  isOptional,
  around,
}: {
  form: Form<Values>;
  name: Text<Values>;
  label: string;
  hint?: ReactNode;
  isOptional?: boolean;
  around?: Place | null;
}) {
  const typed = form.values[name] as string;
  const place = useMemo(() => parsePlace(typed), [typed]);
  const set = (value: string) => form.set({ [name]: value } as Partial<Values>);
  return (
    <div className="place-field">
      <Field
        label={label}
        hint={hint ?? t('place.hint')}
        error={typed.trim() && !place ? t('place.wrong') : undefined}
        isOptional={isOptional}
      >
        {(attributes) => (
          <input
            {...attributes}
            required={!isOptional}
            value={typed}
            placeholder="41.31110, 69.27970"
            autoComplete="off"
            onChange={(event) => set(event.target.value)}
          />
        )}
      </Field>
      <PlaceMap place={place} around={around} onChange={(chosen) => set(placeText(chosen))} />
    </div>
  );
}
