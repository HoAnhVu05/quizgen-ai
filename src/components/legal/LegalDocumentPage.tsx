import React, { useEffect } from 'react';
import { ArrowLeft, FileText, Mail, RefreshCcw, ShieldCheck } from 'lucide-react';
import {
  LEGAL_DOCUMENTS,
  LEGAL_SUPPORT_EMAIL,
  LEGAL_TAB_ORDER,
  LEGAL_UPDATED_DATE,
  type LegalPageKey,
} from './legalContent';

export interface LegalDocumentPageProps {
  activePage: LegalPageKey;
  onSelectPage: (page: LegalPageKey) => void;
  onBack: () => void;
}

const TAB_ICONS: Record<LegalPageKey, React.FC<{ className?: string }>> = {
  terms: FileText,
  privacy: ShieldCheck,
  refund: RefreshCcw,
};

const TAB_TEST_IDS: Record<LegalPageKey, string> = {
  terms: 'legal-tab-terms-btn',
  privacy: 'legal-tab-privacy-btn',
  refund: 'legal-tab-refund-btn',
};

export const LegalDocumentPage: React.FC<LegalDocumentPageProps> = ({
  activePage,
  onSelectPage,
  onBack,
}) => {
  const doc = LEGAL_DOCUMENTS[activePage];

  useEffect(() => {
    if (typeof document !== 'undefined') {
      document.title = `${doc.title} — QuizGen AI`;
    }
    return () => {
      if (typeof document !== 'undefined') {
        document.title = 'QuizGen AI — Cổng Khảo thí & Ngân hàng Đề thi Học thuật';
      }
    };
  }, [doc.title]);

  const scrollToSection = (sectionId: string) => {
    const el = document.getElementById(`legal-section-${sectionId}`);
    if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  return (
    <div className="min-h-screen w-full bg-[#f3f7f8] text-slate-800 font-sans flex flex-col">
      <header className="sticky top-0 z-20 bg-white/95 backdrop-blur-md border-b border-slate-200/80">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 py-3 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <img
              src="/favicon.png"
              alt="QuizGen AI"
              className="w-9 h-9 rounded-xl border border-slate-200 bg-white object-contain shrink-0"
            />
            <div className="min-w-0">
              <div className="text-sm font-extrabold text-slate-900 tracking-tight truncate">
                QuizGen AI
              </div>
              <div className="text-[11px] text-slate-500 truncate">
                Trung tâm Pháp lý &amp; Chính sách
              </div>
            </div>
          </div>

          <button
            type="button"
            data-testid="legal-back-home-btn"
            onClick={onBack}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-xs font-bold text-slate-700 transition-colors cursor-pointer shrink-0"
          >
            <ArrowLeft className="w-3.5 h-3.5 text-[#008689]" />
            <span>Quay lại QuizGen AI</span>
          </button>
        </div>

        <div className="max-w-6xl mx-auto px-4 sm:px-6 pb-2.5 flex items-center gap-2 overflow-x-auto">
          {LEGAL_TAB_ORDER.map((key) => {
            const tabDoc = LEGAL_DOCUMENTS[key];
            const Icon = TAB_ICONS[key];
            const isActive = key === activePage;
            return (
              <button
                key={key}
                type="button"
                data-testid={TAB_TEST_IDS[key]}
                onClick={() => onSelectPage(key)}
                className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl text-xs font-bold whitespace-nowrap transition-all cursor-pointer border ${
                  isActive
                    ? 'bg-[#008689] text-white border-[#008689] shadow-sm'
                    : 'bg-slate-50 text-slate-600 border-slate-200 hover:bg-slate-100'
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                <span>{tabDoc.tabLabel}</span>
              </button>
            );
          })}
        </div>
      </header>

      <main className="flex-1 max-w-6xl w-full mx-auto px-4 sm:px-6 py-6 sm:py-8 grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        <aside className="hidden lg:block lg:col-span-3 sticky top-28">
          <div className="bg-white rounded-2xl border border-slate-200 p-4 shadow-sm space-y-3">
            <h2 className="text-[11px] font-extrabold uppercase tracking-wider text-slate-400">
              Mục lục nhanh
            </h2>
            <nav className="space-y-1">
              {doc.sections.map((section) => (
                <button
                  key={section.id}
                  type="button"
                  data-testid="legal-toc-item-btn"
                  data-section-id={section.id}
                  onClick={() => scrollToSection(section.id)}
                  className="w-full text-left px-2.5 py-1.5 rounded-lg text-xs font-medium text-slate-600 hover:bg-[#008689]/10 hover:text-[#006d70] transition-colors cursor-pointer"
                >
                  {section.heading}
                </button>
              ))}
            </nav>
          </div>
        </aside>

        <article className="lg:col-span-9 bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="bg-gradient-to-r from-[#008689] via-[#007073] to-[#005c5f] px-6 sm:px-8 py-6 text-white space-y-2">
            <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-white/15 text-[11px] font-semibold">
              Cập nhật hiệu lực: {doc.effectiveDate}
            </div>
            <h1 className="text-xl sm:text-2xl font-extrabold tracking-tight">{doc.title}</h1>
            <p className="text-xs sm:text-sm text-teal-50 leading-relaxed max-w-2xl">
              {doc.subtitle}
            </p>
          </div>

          <div className="px-6 sm:px-8 py-6 space-y-7">
            {doc.sections.map((section) => (
              <section
                key={section.id}
                id={`legal-section-${section.id}`}
                className="scroll-mt-28 space-y-3"
              >
                <h2 className="text-base font-extrabold text-slate-900 pb-1.5 border-b border-slate-100">
                  {section.heading}
                </h2>
                {section.paragraphs.map((para, idx) => (
                  <p key={idx} className="text-sm text-slate-700 leading-relaxed">
                    {para}
                  </p>
                ))}
                {section.bullets && section.bullets.length > 0 && (
                  <ul className="space-y-2 pl-5 list-disc text-sm text-slate-700 leading-relaxed">
                    {section.bullets.map((item, idx) => (
                      <li key={idx}>{item}</li>
                    ))}
                  </ul>
                )}
                {section.callout && (
                  <div className="rounded-xl border border-[#008689]/25 bg-[#008689]/5 px-4 py-3 text-xs sm:text-sm text-[#005c5f] font-medium leading-relaxed">
                    {section.callout}
                  </div>
                )}
              </section>
            ))}
          </div>
        </article>
      </main>

      <footer className="border-t border-slate-200 bg-white mt-auto">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 py-4 flex flex-col sm:flex-row items-center justify-between gap-2 text-xs text-slate-500">
          <span>&copy; 2026 QuizGen AI — Hiệu lực từ {LEGAL_UPDATED_DATE}</span>
          <a
            href={`mailto:${LEGAL_SUPPORT_EMAIL}`}
            data-testid="legal-contact-email-link"
            className="inline-flex items-center gap-1.5 font-semibold text-[#008689] hover:text-[#006d70] transition-colors"
          >
            <Mail className="w-3.5 h-3.5" />
            <span>{LEGAL_SUPPORT_EMAIL}</span>
          </a>
        </div>
      </footer>
    </div>
  );
};
