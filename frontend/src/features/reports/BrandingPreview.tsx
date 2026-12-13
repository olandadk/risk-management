import type { CSSProperties } from 'react';
import { useTranslation } from 'react-i18next';
import { PRIMARY_COLOR_PATTERN, prefersLightText } from './api';

interface BrandingPreviewProps {
  tenantName: string;
  primaryColor: string | null | undefined;
  unitLabel?: string;
}

/**
 * Skitse af PDF-forside og PowerPoint-titelslide (UX-015 brandingpreview, UX-023). Kun tenantnavn
 * og primærfarve varierer; logoet indgår ikke i rapporterne (F10-01). Ugyldig/manglende farve
 * vises med appens primærfarve, som backend erstatter med standarden fra 02.
 */
export function BrandingPreview({ tenantName, primaryColor, unitLabel }: BrandingPreviewProps) {
  const { t } = useTranslation();
  const valid = primaryColor && PRIMARY_COLOR_PATTERN.test(primaryColor) ? primaryColor : null;
  const style = valid ? ({ '--brand-primary': valid } as CSSProperties) : undefined;
  const tone = valid && !prefersLightText(valid) ? 'brand-preview--dark-text' : 'brand-preview--light-text';
  const unit = unitLabel ?? t('report.preview.unitPlaceholder');
  return (
    <div className={`brand-preview ${tone}`} style={style} data-testid="brand-preview">
      <figure className="brand-preview__item">
        <div className="brand-preview__page brand-preview__page--pdf" aria-hidden="true">
          <div className="brand-preview__band">
            <span className="brand-preview__tenant">{tenantName}</span>
            <span className="brand-preview__title">{t('report.preview.title')}</span>
            <span className="brand-preview__unit">{unit}</span>
          </div>
        </div>
        <figcaption>{t('report.preview.pdf')}</figcaption>
      </figure>
      <figure className="brand-preview__item">
        <div className="brand-preview__page brand-preview__page--slide" aria-hidden="true">
          <div className="brand-preview__band">
            <span className="brand-preview__tenant">{tenantName}</span>
            <span className="brand-preview__title">{t('report.preview.title')}</span>
            <span className="brand-preview__unit">{unit}</span>
          </div>
        </div>
        <figcaption>{t('report.preview.pptx')}</figcaption>
      </figure>
    </div>
  );
}
