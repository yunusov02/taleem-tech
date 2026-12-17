type Limits = { width: number; height: number };

/**
 * A photo of ten megabytes becomes a small picture before it is sent. A photo is kept
 * as JPEG (many times smaller), a logo as PNG: it may be transparent.
 */
export async function makeSmall(
  file: File,
  { width, height }: Limits,
  type: 'image/png' | 'image/jpeg' = 'image/png',
): Promise<Blob> {
  const url = URL.createObjectURL(file);
  try {
    const image = new Image();
    image.src = url;
    await image.decode();
    const scale = Math.min(height / image.naturalHeight, width / image.naturalWidth, 1);
    const canvas = document.createElement('canvas');
    canvas.width = Math.max(1, Math.round(image.naturalWidth * scale));
    canvas.height = Math.max(1, Math.round(image.naturalHeight * scale));
    const context = canvas.getContext('2d');
    if (type === 'image/jpeg' && context) {
      context.fillStyle = '#fff'; // otherwise what is transparent becomes black
      context.fillRect(0, 0, canvas.width, canvas.height);
    }
    context?.drawImage(image, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise<Blob | null>((done) => canvas.toBlob(done, type, 0.86));
    if (!blob) throw new Error('The browser could not draw the picture');
    return blob;
  } finally {
    URL.revokeObjectURL(url);
  }
}

// The server takes no more (backend/apps/pictures.py).
const MOST_BYTES = 300 * 1024;

/** A photo with many details becomes smaller until the server takes it. */
export async function makeFit(file: File, { width, height }: Limits): Promise<Blob> {
  let blob: Blob;
  let scale = 1;
  do {
    blob = await makeSmall(file, { width: width * scale, height: height * scale }, 'image/jpeg');
    scale *= 0.8;
  } while (blob.size > MOST_BYTES && scale > 0.2);
  return blob;
}

/** `api.PUT(path, { ...asFile(blob) })` */
export function asFile(content: Blob, name = 'picture') {
  return {
    body: { file: '' },
    bodySerializer: () => {
      const form = new FormData();
      form.append('file', content, name);
      return form;
    },
  };
}
