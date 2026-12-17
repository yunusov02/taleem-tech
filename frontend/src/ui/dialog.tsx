import { X } from 'lucide-react';
import { useEffect, useId, useRef, type ReactNode, type SyntheticEvent } from 'react';
import { t } from '@/i18n';
import { IconButton } from './button';
import { createStore } from './store';

/** The open dialogs, the topmost is the last. Nothing outside of it can be seen well or pressed. */
export const openDialogs = createStore<HTMLDialogElement[]>([]);

/**
 * The browser keeps the focus inside and closes it with Esc. Full width on a phone.
 * A press beside it closes it too, unless something is typed: that would be lost.
 */
export function Dialog({
  title,
  onClose,
  isWide,
  children,
}: {
  title: ReactNode;
  onClose: () => void;
  isWide?: boolean;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const isTouched = useRef(false);
  const titleId = useId();

  function touch({ type, target }: SyntheticEvent) {
    if (!(target instanceof Element) || !target.closest('form')) return;
    if (type === 'input' || target.closest('[aria-pressed]')) isTouched.current = true;
  }

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (!dialog.open) dialog.showModal();
    openDialogs.set([...openDialogs.get(), dialog]);
    return () => {
      openDialogs.set(openDialogs.get().filter((other) => other !== dialog));
      dialog.close();
    };
  }, []);

  return (
    <dialog
      ref={ref}
      className={isWide ? 'dialog dialog--wide' : 'dialog'}
      aria-labelledby={titleId}
      onCancel={(event) => {
        // A file dialog or a nested dialog sends this event as well.
        if (event.target !== ref.current) return;
        event.preventDefault();
        onClose();
      }}
      onInput={touch}
      onClick={touch}
      onPointerDown={(event) => {
        if (event.target !== ref.current || isTouched.current) return;
        // Its scrollbar is the dialog as well.
        const { left, right, top, bottom } = ref.current.getBoundingClientRect();
        const { clientX: x, clientY: y } = event;
        if (x < left || x > right || y < top || y > bottom) onClose();
      }}
    >
      <div className="dialog__body">
        <header className="dialog__head">
          <h2 id={titleId}>{title}</h2>
          <IconButton icon={X} label={t('action.close')} onClick={onClose} />
        </header>
        {children}
      </div>
    </dialog>
  );
}
