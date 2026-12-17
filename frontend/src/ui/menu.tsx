import { Ellipsis, type LucideIcon } from 'lucide-react';
import { useEffect, useLayoutEffect, useRef, useState } from 'react';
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
  const list = useRef<HTMLUListElement>(null);

  useLayoutEffect(() => {
    if (!isOpen) return;
    // Above everything: no list or sheet cuts it off.
    list.current?.showPopover?.();
    const follow = () => put(list.current, ref.current);
    follow();
    window.addEventListener('scroll', follow, true);
    window.addEventListener('resize', follow);
    return () => {
      window.removeEventListener('scroll', follow, true);
      window.removeEventListener('resize', follow);
    };
  }, [isOpen]);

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
        <ul className="menu__list" popover="manual" ref={list}>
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

const GAP = 4;
const EDGE = 8;

/** Under the button, or over it when there is no room below. */
function put(list: HTMLElement | null, button: HTMLElement | null) {
  if (!list || !button) return;
  const at = button.getBoundingClientRect();
  const { offsetWidth: width, offsetHeight: height } = list;
  const bar = document.querySelector('.tabbar')?.getBoundingClientRect();
  const isBarBelow = bar && bar.height > 0 && !button.closest('dialog');
  const floor = isBarBelow ? bar.top : window.innerHeight;
  const isBelow = at.bottom + GAP + height <= floor - EDGE || at.top - GAP - height < EDGE;
  list.style.top = `${isBelow ? at.bottom + GAP : at.top - GAP - height}px`;
  list.style.left = `${Math.max(EDGE, at.right - width)}px`;
}
