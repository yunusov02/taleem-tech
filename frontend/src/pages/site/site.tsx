import { ExternalLink } from 'lucide-react';
import { useEffect, useState } from 'react';
import { $api, api, type Schema } from '@/api/client';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { Button } from '@/ui/button';
import { CheckField, ChoiceField, Field, TextAreaField, TextField, useForm } from '@/ui/form';
import { LinkLine } from '@/ui/link-line';
import { toast } from '@/ui/overlays';
import { Load, Page, Segments, Sheet } from '@/ui/page';
import { Blocks } from './blocks';
import { COVER, type Site } from './kinds';
import { SitePicture } from './picture';
import { Preview } from './preview';

const COLOURS: Schema['SiteColour'][] = ['blue', 'green', 'violet', 'orange', 'red', 'ink'];
const FORM = 'site-form';

/** The public page of the centre: parents find it, read it and leave their number. */
export function SitePage() {
  const query = $api.useQuery('get', '/site');
  return (
    <Load query={query}>
      {({ link, ...site }) => <Editor key={link} saved={site} link={link} />}
    </Load>
  );
}

function Editor({ saved, link }: { saved: Site; link: string }) {
  const [side, setSide] = useState<'edit' | 'look'>('edit');
  const form = useForm<Site>(saved, async (site) => {
    await send(api.PUT('/site', { body: site }));
    toast(site.is_published ? t('site.savedOpen') : t('common.saved'));
  });
  const site = form.values;
  const isChanged = JSON.stringify(site) !== JSON.stringify(saved);

  useEffect(() => {
    if (!isChanged) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    addEventListener('beforeunload', warn);
    return () => removeEventListener('beforeunload', warn);
  }, [isChanged]);

  return (
    <Page
      title={t('menu.site')}
      note={isChanged && <span>{t('site.unsaved')}</span>}
      actions={
        <>
          {saved.is_published && (
            <a className="button button--plain" href={link} target="_blank" rel="noreferrer">
              <ExternalLink aria-hidden />
              {t('site.open')}
            </a>
          )}
          <Button variant="primary" type="submit" form={FORM} isBusy={form.isBusy}>
            {t('action.save')}
          </Button>
        </>
      }
    >
      <div className="site-sides">
        <Segments
          label={t('menu.site')}
          value={side}
          options={[
            { value: 'edit', label: t('site.edit') },
            { value: 'look', label: t('site.preview') },
          ]}
          onChange={setSide}
        />
      </div>
      <div className="site-editor" data-side={side}>
        <form id={FORM} onSubmit={form.submit} className="site-editor__form">
          {form.problem && (
            <p className="form-error" role="alert">
              {form.problem}
            </p>
          )}
          <Sheet>
            <div className="form">
              <CheckField
                form={form}
                name="is_published"
                label={t('site.published')}
                hint={t('site.publishedHint')}
              />
              {saved.is_published && <LinkLine label={t('site.link')} link={link} />}
              <TextField
                form={form}
                name="slug"
                label={t('site.address')}
                hint={t(saved.is_published ? 'site.addressWarning' : 'site.addressHint')}
                pattern="[a-z][a-z0-9\-]{2,39}"
                maxLength={40}
                autoComplete="off"
                spellCheck={false}
              />
              <TextField
                form={form}
                name="headline"
                label={t('site.headline')}
                hint={t('site.headlineHint')}
                minLength={3}
                maxLength={120}
              />
              <TextAreaField
                form={form}
                name="intro"
                label={t('site.intro')}
                rows={3}
                maxLength={600}
                isOptional
              />
              <Field label={t('site.cover')} hint={t('site.coverHint')} isOptional>
                {({ id }) => (
                  <div id={id}>
                    <SitePicture
                      id={site.cover_id}
                      limits={COVER}
                      onChange={(cover_id) => form.set({ cover_id })}
                    />
                  </div>
                )}
              </Field>
              <fieldset className="field">
                <legend>{t('site.colour')}</legend>
                <div className="swatches">
                  {COLOURS.map((colour) => (
                    <label key={colour} title={t(`siteColour.${colour}`)}>
                      <input
                        type="radio"
                        name="colour"
                        aria-label={t(`siteColour.${colour}`)}
                        checked={site.colour === colour}
                        onChange={() => form.set({ colour })}
                      />
                      <span data-colour={colour} />
                    </label>
                  ))}
                </div>
              </fieldset>
              <ChoiceField
                form={form}
                name="language"
                label={t('site.language')}
                options={[
                  { value: 'uz', label: "O'zbekcha" },
                  { value: 'ru', label: 'Русский' },
                ]}
              />
            </div>
          </Sheet>
          <Sheet title={t('site.blocks')}>
            <p className="muted site-editor__note">{t('site.blocksHint')}</p>
            <Blocks blocks={site.blocks} onChange={(blocks) => form.set({ blocks })} />
            <CheckField form={form} name="shows_prices" label={t('site.showsPrices')} />
          </Sheet>
          <Sheet title={t('site.social')}>
            <div className="form">
              {(['telegram', 'instagram', 'youtube'] as const).map((name) => (
                <Field key={name} label={t(`site.${name}`)} error={form.wrong(name)} isOptional>
                  {(attributes) => (
                    <input
                      {...attributes}
                      value={site[name] ?? ''}
                      placeholder="@markaz"
                      maxLength={80}
                      autoComplete="off"
                      onChange={(event) => form.set({ [name]: event.target.value || null })}
                    />
                  )}
                </Field>
              ))}
              <p className="muted">{t('site.phoneHint')}</p>
            </div>
          </Sheet>
          <div className="form-actions">
            <Button variant="primary" type="submit" isBusy={form.isBusy}>
              {t('action.save')}
            </Button>
          </div>
        </form>
        <Preview site={site} />
      </div>
    </Page>
  );
}
