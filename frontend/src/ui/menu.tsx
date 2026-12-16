import { Ellipsis, type LucideIcon } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { IconButton } from './button';

export type MenuAction = {
  label: string;
  icon?: LucideIcon;
  isDangerous?: boolean;
  onSelect: () => void;
};

/** Less frequent actions with one thing. */
export function Menu({ label, actions }: { label: string; actions: MenuAction[] }) {
  const [isOpen, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!isOpen) return;
    function close(event: Event) {
      if (event instanceof KeyboardEvent ? event.key === 'Escape' : !ref.current?.contains(event.target as Node))
        setOpen(false);
    }
    document.addEventListener('pointerdown', close);
    document.addEventListener('keydown', close);
    return () => {
      document.removeEventListener('pointerdown', close);
      document.removeEventListener('keydown', close);
    };
  }, [isOpen]);

  if (!actions.length) return null;
  return (
    <div className="menu" ref={ref}>
      <IconButton
        icon={Ellipsis}
        label={label}
        aria-expanded={isOpen}
        onClick={() => setOpen(!isOpen)}
      />
      {isOpen && (
        <ul className="menu__list">
          {actions.map(({ label: text, icon: Icon, isDangerous, onSelect }) => (
            <li key={text}>
              <button
                type="button"
                data-danger={isDangerous || undefined}
                onClick={() => {
                  setOpen(false);
                  onSelect();
                }}
              >
                {Icon && <Icon aria-hidden />}
                {text}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
