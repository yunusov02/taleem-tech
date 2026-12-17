import type { Schema } from '@/api/client';

/** The logo and the name of the centre. Without a logo our own mark stands there. */
export function Brand({ centre }: { centre: Schema['CurrentCentre'] }) {
  return (
    <span className="brand">
      {centre.logo_url ? (
        <img className="brand__logo" src={centre.logo_url} alt="" />
      ) : (
        <span className="logo__mark brand__mark" aria-hidden>
          T
        </span>
      )}
      <span className="brand__name" title={centre.name}>
        {centre.name}
      </span>
    </span>
  );
}
