import { ArrowDown, ArrowUp, ChevronDown, Plus, X } from 'lucide-react';
import { useId, useState } from 'react';
import { t } from '@/i18n';
import { Button, IconButton } from '@/ui/button';
import { Field } from '@/ui/form';
import { LINES, MOST_ITEMS, moved, type Block, type Item, type Parts } from './kinds';
import { SitePicture } from './picture';

/** The parts of the page in their order: what is on, what is off and what is in them. */
export function Blocks({
  blocks,
  onChange,
}: {
  blocks: Block[];
  onChange: (blocks: Block[]) => void;
}) {
  const [opened, setOpened] = useState<string | null>(null);
  return (
    <ol className="site-blocks">
      {blocks.map((block, index) => (
        <li key={block.kind} data-off={!block.is_shown || undefined}>
          <BlockHead
            block={block}
            isOpen={opened === block.kind}
            onOpen={() => setOpened(opened === block.kind ? null : block.kind)}
            onShow={(is_shown) => {
              onChange(blocks.with(index, { ...block, is_shown }));
              if (is_shown) setOpened(block.kind);
            }}
            onUp={index > 0 ? () => onChange(moved(blocks, index, index - 1)) : undefined}
            onDown={
              index < blocks.length - 1
                ? () => onChange(moved(blocks, index, index + 1))
                : undefined
            }
          />
          {opened === block.kind && (
            <BlockBody block={block} onChange={(next) => onChange(blocks.with(index, next))} />
          )}
        </li>
      ))}
    </ol>
  );
}

function BlockHead({
  block,
  isOpen,
  onOpen,
  onShow,
  onUp,
  onDown,
}: {
  block: Block;
  isOpen: boolean;
  onOpen: () => void;
  onShow: (isShown: boolean) => void;
  onUp?: () => void;
  onDown?: () => void;
}) {
  const name = t(`siteBlock.${block.kind}`);
  return (
    <div className="site-blocks__head">
      <input
        type="checkbox"
        aria-label={t('site.show', { name })}
        checked={block.is_shown ?? true}
        onChange={(event) => onShow(event.target.checked)}
      />
      <button type="button" aria-expanded={isOpen} onClick={onOpen}>
        {name}
        <ChevronDown aria-hidden />
      </button>
      <IconButton icon={ArrowUp} label={t('list.up')} disabled={!onUp} onClick={onUp} />
      <IconButton icon={ArrowDown} label={t('list.down')} disabled={!onDown} onClick={onDown} />
    </div>
  );
}

function BlockBody({ block, onChange }: { block: Block; onChange: (block: Block) => void }) {
  const parts = LINES[block.kind];
  const items = block.items ?? [];
  const hint = t(`siteHint.${block.kind}`);
  return (
    <div className="site-blocks__body">
      <p className="muted">
        {hint} {parts?.isPersonal && t('site.consent')}
      </p>
      <Field label={t('site.blockTitle')} isOptional>
        {(attributes) => (
          <input
            {...attributes}
            maxLength={80}
            placeholder={t(`siteBlock.${block.kind}`)}
            value={block.title ?? ''}
            onChange={(event) => onChange({ ...block, title: event.target.value })}
          />
        )}
      </Field>
      <Field label={t('site.blockText')} isOptional={block.kind !== 'about'}>
        {(attributes) => (
          <textarea
            {...attributes}
            rows={block.kind === 'about' ? 6 : 2}
            maxLength={2000}
            value={block.text ?? ''}
            onChange={(event) => onChange({ ...block, text: event.target.value })}
          />
        )}
      </Field>
      {parts && (
        <Lines
          parts={parts}
          items={items}
          onChange={(next) => onChange({ ...block, items: next })}
        />
      )}
    </div>
  );
}

function Lines({
  parts,
  items,
  onChange,
}: {
  parts: Parts;
  items: Item[];
  onChange: (items: Item[]) => void;
}) {
  return (
    <>
      <ol className="site-lines">
        {items.map((item, index) => (
          // Lines have no names of their own: they are known by their place.
          <Line
            key={index}
            place={index + 1}
            parts={parts}
            item={item}
            onChange={(next) => onChange(items.with(index, next))}
            onUp={index > 0 ? () => onChange(moved(items, index, index - 1)) : undefined}
            onRemove={() => onChange(items.filter((_, other) => other !== index))}
          />
        ))}
      </ol>
      {items.length < MOST_ITEMS && (
        <Button
          size="small"
          icon={Plus}
          onClick={() => onChange([...items, { title: '', text: '', picture_id: null }])}
        >
          {t('action.add')}
        </Button>
      )}
    </>
  );
}

function Line({
  place,
  parts,
  item,
  onChange,
  onUp,
  onRemove,
}: {
  place: number;
  parts: Parts;
  item: Item;
  onChange: (item: Item) => void;
  onUp?: () => void;
  onRemove: () => void;
}) {
  const id = useId();
  return (
    <li>
      <div className="site-lines__fields">
        <label htmlFor={`${id}-title`} className="visually-hidden">
          {t(parts.title)} {place}
        </label>
        <input
          id={`${id}-title`}
          maxLength={150}
          placeholder={t(parts.title)}
          value={item.title ?? ''}
          onChange={(event) => onChange({ ...item, title: event.target.value })}
        />
        {parts.text && (
          <>
            <label htmlFor={`${id}-text`} className="visually-hidden">
              {t(parts.text)} {place}
            </label>
            <textarea
              id={`${id}-text`}
              rows={2}
              maxLength={800}
              placeholder={t(parts.text)}
              value={item.text ?? ''}
              onChange={(event) => onChange({ ...item, text: event.target.value })}
            />
          </>
        )}
        {parts.picture && (
          <SitePicture
            id={item.picture_id}
            limits={parts.picture}
            onChange={(picture_id) => onChange({ ...item, picture_id })}
          />
        )}
      </div>
      <div className="site-lines__actions">
        <IconButton icon={X} label={t('list.remove')} onClick={onRemove} />
        <IconButton icon={ArrowUp} label={t('list.up')} disabled={!onUp} onClick={onUp} />
      </div>
    </li>
  );
}
