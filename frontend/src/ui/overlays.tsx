import { CircleAlert, CircleCheck, X } from 'lucide-react';
import { useState } from 'react';
import { problem } from '@/api/problem';
import { t } from '@/i18n';
import { Button } from './button';
import { Dialog } from './dialog';
import { createStore } from './store';

// --- short messages -------------------------------------------------------

type Toast = { id: number; text: string; isError: boolean };
const toasts = createStore<Toast[]>([]);
let lastId = 0;

function removeToast(id: number) {
  toasts.set(toasts.get().filter((toast) => toast.id !== id));
}

export function toast(text: string, isError = false): void {
  const id = ++lastId;
  toasts.set([...toasts.get().slice(-2), { id, text, isError }]);
  setTimeout(() => removeToast(id), isError ? 8000 : 3500);
}

// --- questions ------------------------------------------------------------

type Question = { title: string; text?: string; action: string; isDangerous?: boolean };
const question = createStore<(Question & { answer: (yes: boolean) => void }) | null>(null);

/** `if (await ask({ title, action })) ...` */
export function ask(asked: Question): Promise<boolean> {
  return new Promise((resolve) => {
    question.set({
      ...asked,
      answer(yes) {
        question.set(null);
        resolve(yes);
      },
    });
  });
}

/** For buttons that act at once: says how it went. */
export function useAction() {
  const [isBusy, setBusy] = useState(false);
  async function run(action: () => Promise<unknown>, done?: string): Promise<boolean> {
    setBusy(true);
    try {
      await action();
      if (done) toast(done);
      return true;
    } catch (error) {
      toast(problem(error), true);
      return false;
    } finally {
      setBusy(false);
    }
  }
  return { run, isBusy };
}

/** Drawn once, above everything. */
export function Overlays() {
  const asked = question.use();
  return (
    <>
      {asked && (
        <Dialog title={asked.title} onClose={() => asked.answer(false)}>
          {asked.text && <p className="muted">{asked.text}</p>}
          <div className="form-actions">
            <Button
              variant={asked.isDangerous ? 'danger' : 'primary'}
              onClick={() => asked.answer(true)}
            >
              {asked.action}
            </Button>
            <Button onClick={() => asked.answer(false)}>{t('action.back')}</Button>
          </div>
        </Dialog>
      )}
      <div className="toasts" role="status" aria-live="polite">
        {toasts.use().map(({ id, text, isError }) => (
          <div key={id} className={isError ? 'toast toast--error' : 'toast'}>
            {isError ? <CircleAlert aria-hidden /> : <CircleCheck aria-hidden />}
            <span>{text}</span>
            <button type="button" aria-label={t('action.close')} onClick={() => removeToast(id)}>
              <X aria-hidden />
            </button>
          </div>
        ))}
      </div>
    </>
  );
}
