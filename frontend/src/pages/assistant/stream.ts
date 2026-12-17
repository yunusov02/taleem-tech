import { api, type ErrorBody } from '@/api/client';

type Event =
  | { type: 'chat'; id: string }
  | { type: 'tool'; name: string }
  | { type: 'text'; text: string }
  | { type: 'error'; code: ErrorBody['code'] };

/** Sends a question and tells what happens until the answer is complete. */
export async function askAssistant(
  question: string,
  chatId: string | null,
  onEvent: (event: Event) => void,
): Promise<void> {
  const { data, error } = await api.POST('/assistant/questions', {
    body: { question, chat_id: chatId },
    parseAs: 'stream',
  });
  if (!data) throw error;
  await readEvents(data as ReadableStream<Uint8Array>, (text) =>
    onEvent(JSON.parse(text) as Event),
  );
}

/** Server-sent events. A piece of the stream may end in the middle of a letter. */
export async function readEvents(
  stream: ReadableStream<Uint8Array>,
  onData: (text: string) => void,
): Promise<void> {
  const reader = stream.getReader();
  const decoder = new TextDecoder();
  let rest = '';
  for (;;) {
    const { done, value } = await reader.read();
    rest += decoder.decode(value, { stream: !done });
    const events = rest.split('\n\n');
    rest = events.pop() ?? '';
    for (const event of events) if (event.startsWith('data: ')) onData(event.slice(6));
    if (done) return;
  }
}
