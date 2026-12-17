import { expect, test } from 'vitest';
import { readEvents } from './stream';

test('pieces of any size', async () => {
  const bytes = new TextEncoder().encode(
    ': still here\n\ndata: {"text":"oʻquvchi"}\n\ndata: {"text":"ҳа"}\n\n',
  );
  for (const size of [1, 3, 7, 1000]) {
    const stream = new ReadableStream<Uint8Array>({
      start(controller) {
        for (let at = 0; at < bytes.length; at += size)
          controller.enqueue(bytes.slice(at, at + size));
        controller.close();
      },
    });
    const told: string[] = [];
    await readEvents(stream, (text) => told.push(text));
    expect(told).toEqual(['{"text":"oʻquvchi"}', '{"text":"ҳа"}']);
  }
});
