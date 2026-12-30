import React from 'react';

export interface EvidenceItem {
  type: string;
  page?: number | null;
  tileIndex?: number | null;
  mediaPath?: string;
  matchedTerm?: string;
  snippet?: string;
  score?: number | null;
  note?: string;
  thumbnailBase64?: string;
}

export interface ModerationEvidenceResponse {
  documentId: string;
  name: string;
  ext: string;
  status: string;
  totalPages: number;
  moderationCategory: string;
  moderationReason: string;
  strikeNotice?: string;
  moderationConfidence?: number | null;
  hasPhysicalFile: boolean;
  evidence: {
    evidenceVersion?: number;
    summary: string;
    strikeNotice?: string;
    category: string;
    totalPages: number;
    items: EvidenceItem[];
  };
  inlinePreviewPages: Array<{ page: number; text: string; imageBase64?: string }>;
}

export const CAT_BADGE_MAP: Record<string, { label: string; cls: string }> = {
  nsfw_explicit: { label: 'Nội dung 18+ / Nhạy cảm', cls: 'bg-rose-50 text-rose-700 border-rose-200' },
  harmful_spam: { label: 'Spam / Độc hại', cls: 'bg-rose-50 text-rose-700 border-rose-200' },
  spam_ads_scam: { label: 'Quảng cáo / Lừa đảo', cls: 'bg-rose-50 text-rose-700 border-rose-200' },
  repeat_evasion_similar: { label: 'Tái tải đối phó tệp cấm', cls: 'bg-rose-50 text-rose-700 border-rose-200' },
  manga_comic: { label: 'Truyện tranh / Manga', cls: 'bg-amber-50 text-amber-800 border-amber-200' },
  fiction_novel: { label: 'Tiểu thuyết giải trí', cls: 'bg-amber-50 text-amber-800 border-amber-200' },
  personal_pii_junk: { label: 'Hồ sơ cá nhân / CV', cls: 'bg-amber-50 text-amber-800 border-amber-200' },
  invoice_receipt_form: { label: 'Hóa đơn / Biểu mẫu', cls: 'bg-amber-50 text-amber-800 border-amber-200' },
  technical_junk: { label: 'Log máy chủ / Dữ liệu thô', cls: 'bg-amber-50 text-amber-800 border-amber-200' },
  unrelated_junk: { label: 'Phi học thuật / Rác', cls: 'bg-slate-100 text-slate-700 border-slate-200' },
  academic_reference: { label: 'Cần Admin hậu kiểm', cls: 'bg-teal-50 text-teal-700 border-teal-200' },
};

export function normalizeDocExt(ext?: string | null, fileName?: string | null): string {
  const cleaned = String(ext || '').trim().toLowerCase().replace(/^\.+/, '');
  if (cleaned) return cleaned;
  const cleanName = String(fileName || '').split('?')[0].split('#')[0].trim();
  if (cleanName.includes('.')) {
    return cleanName.split('.').pop()?.toLowerCase() || '';
  }
  return '';
}

export function collectViolationPages(
  items: EvidenceItem[],
  inlinePages: Array<{ page: number }>
): number[] {
  const pageSet = new Set<number>();
  for (const it of items) {
    if (typeof it?.page === 'number' && Number.isFinite(it.page) && it.page > 0) {
      pageSet.add(it.page);
    }
  }
  for (const pg of inlinePages) {
    if (typeof pg?.page === 'number' && Number.isFinite(pg.page) && pg.page > 0) {
      pageSet.add(pg.page);
    }
  }
  return Array.from(pageSet).sort((a, b) => a - b);
}

export function renderHighlighted(snippet: string, term?: string): React.ReactNode {
  const cleanTerm = (term || '').trim();
  if (!cleanTerm) return snippet;
  const escaped = cleanTerm.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  return snippet.split(new RegExp(`(${escaped})`, 'gi')).map((part, idx) =>
    part.toLowerCase() === cleanTerm.toLowerCase()
      ? React.createElement(
          'mark',
          { key: idx, className: 'bg-rose-200/80 text-rose-950 font-bold rounded px-0.5' },
          part
        )
      : React.createElement(React.Fragment, { key: idx }, part)
  );
}
