import { X } from 'lucide-react';
import { useId, useState, type KeyboardEvent } from 'react';
import { t } from '@/i18n';
import { IconButton } from './button';

export type Found = { id: string; name: string; note?: string };

/** Finds one of many (students) by typing a part of the name or the phone number. */
export function Picker({
  label,
  chosen,
  onChoose,
  useSearch,
  autoFocus,
  isOptional,
}: {
  label: string;
  chosen: Found | null;
  onChoose: (found: Found | null) => void;
  useSearch: (text: string) => { found: Found[]; isLoading: boolean };
  autoFocus?: boolean;
  isOptional?: boolean;
}) {
  const id = useId();
  const [text, setText] = useState('');
  const [active, setActive] = useState(0);
  const { found, isLoading } = useSearch(text.trim());
  const isOpen = text.trim() !== '' && !chosen;

  function choose(row: Found | undefined) {
    if (!row) return;
    onChoose(row);
    setText('');
    setActive(0);
  }

  function onKeyDown(event: KeyboardEvent) {
    if (!isOpen) return;
    if (event.key === 'ArrowDown') setActive((index) => Math.min(index + 1, found.length - 1));
    else if (event.key === 'ArrowUp') setActive((index) => Math.max(index - 1, 0));
    else if (event.key === 'Enter') choose(found[active]);
    else return;
    event.preventDefault();
  }

  return (
    <div className="field picker">
      <label htmlFor={id}>
        {label}
        {isOptional && <span className="field__optional"> {t('common.optional')}</span>}
      </label>
      {chosen ? (
        <div className="picker__chosen">
          <span>
            <strong>{chosen.name}</strong>
            {chosen.note && <small>{chosen.note}</small>}
          </span>
          <IconButton icon={X} label={t('picker.change')} onClick={() => onChoose(null)} />
        </div>
      ) : (
        <input
          id={id}
          role="combobox"
          aria-expanded={isOpen}
          aria-controls={`${id}-list`}
          aria-activedescendant={isOpen && found[active] ? `${id}-${active}` : undefined}
          autoComplete="off"
          autoFocus={autoFocus}
          placeholder={t('picker.hint')}
          value={text}
          onChange={(event) => {
            setText(event.target.value);
            setActive(0);
          }}
          onKeyDown={onKeyDown}
        />
      )}
      {isOpen && (
        <ul id={`${id}-list`} role="listbox" aria-label={label} className="picker__list">
          {found.map((row, index) => (
            <li
              key={row.id}
              id={`${id}-${index}`}
              role="option"
              aria-selected={index === active}
              onPointerDown={(event) => event.preventDefault()}
              onClick={() => choose(row)}
            >
              <strong>{row.name}</strong>
              {row.note && <small>{row.note}</small>}
            </li>
          ))}
          {!found.length && (
            <li className="picker__none">
              {isLoading ? t('common.loading') : t('picker.nobody')}
            </li>
          )}
        </ul>
      )}
    </div>
  );
}
