import React, { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { ArrowLeft, Mail } from 'lucide-react';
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

const TAB_TEST_IDS: Record<LegalPageKey, string> = {
  terms: 'legal-tab-terms-btn',
  privacy: 'legal-tab-privacy-btn',
  refund: 'legal-tab-refund-btn',
};

const stripLeadingNumber = (heading: string): string => heading.replace(/^\d+\.\s*/, '');

export const LegalDocumentPage: React.FC<LegalDocumentPageProps> = ({
  activePage,
  onSelectPage,
  onBack,
}) => {
  const doc = LEGAL_DOCUMENTS[activePage];
  const scrollContainerRef = useRef<HTMLDivElement>(null);
  const [activeSectionId, setActiveSectionId] = useState<string>(doc.sections[0]?.id || '');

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

  useLayoutEffect(() => {
    const nextFirst = LEGAL_DOCUMENTS[activePage].sections[0]?.id || '';
    setActiveSectionId(nextFirst);
    const resetTop = () => {
      const container = scrollContainerRef.current;
      if (!container) return;
      container.scrollTop = 0;
      if (typeof container.scrollTo === 'function') {
        container.scrollTo({ top: 0, behavior: 'instant' as ScrollBehavior });
      }
    };
    resetTop();
    const rafId = typeof window !== 'undefined' ? window.requestAnimationFrame(resetTop) : 0;
    return () => {
      if (rafId && typeof window !== 'undefined') window.cancelAnimationFrame(rafId);
    };
  }, [activePage]);

  const handleScroll = () => {
    const container = scrollContainerRef.current;
    if (!container) return;
    const containerTop = container.getBoundingClientRect().top;
    let current = doc.sections[0]?.id || '';
    for (const section of doc.sections) {
      const el = document.getElementById(`legal-section-${section.id}`);
      if (!el) continue;
      if (el.getBoundingClientRect().top - containerTop <= 130) {
        current = section.id;
      }
    }
    setActiveSectionId((prev) => (prev === current ? prev : current));
  };

  const scrollToSection = (sectionId: string) => {
    setActiveSectionId(sectionId);
    const el = document.getElementById(`legal-section-${sectionId}`);
    const container = scrollContainerRef.current;
    if (!el) return;
    if (container) {
      const elRect = el.getBoundingClientRect();
      const containerRect = container.getBoundingClientRect();
      const targetTop = Math.max(0, elRect.top - containerRect.top + container.scrollTop - 88);
      container.scrollTo({ top: targetTop, behavior: 'smooth' });
      return;
    }
    el.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  return (
    <div
      ref={scrollContainerRef}
      onScroll={handleScroll}
      className="h-[100dvh] w-full overflow-y-auto [overflow-anchor:none] bg-[#F8FAFC] text-slate-800 font-sans flex flex-col"
    >
      <header className="sticky top-0 z-30 bg-white/85 backdrop-blur-md border-b border-slate-200/80 shrink-0">
        <div className="max-w-5xl mx-auto px-5 sm:px-8 min-h-[60px] py-2 flex flex-wrap md:flex-nowrap items-center justify-between gap-x-4 gap-y-2">
          <div className="order-1 flex items-center gap-2.5 min-w-0">
            <img
              src="/favicon.png"
              alt="QuizGen AI"
              className="w-8 h-8 rounded-lg border border-slate-200/80 bg-white object-contain shrink-0"
            />
            <div className="flex items-center gap-2 min-w-0 text-sm">
              <span className="font-bold text-slate-900 tracking-tight truncate">QuizGen AI</span>
              <span className="text-slate-300 font-light select-none">/</span>
              <span className="font-medium text-slate-500 truncate">Pháp lý</span>
            </div>
          </div>

          <nav
            aria-label="Chuyển đổi tài liệu pháp lý"
            className="order-3 md:order-2 w-full md:w-auto flex justify-center"
          >
            <div className="inline-flex items-center bg-slate-100/90 p-1 rounded-xl gap-0.5 max-w-full overflow-x-auto">
              {LEGAL_TAB_ORDER.map((key) => {
                const tabDoc = LEGAL_DOCUMENTS[key];
                const isActive = key === activePage;
                return (
                  <button
                    key={key}
                    type="button"
                    data-testid={TAB_TEST_IDS[key]}
                    aria-pressed={isActive}
                    onClick={() => onSelectPage(key)}
                    className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold whitespace-nowrap transition-all cursor-pointer ${
                      isActive
                        ? 'bg-white text-slate-900 shadow-sm'
                        : 'text-slate-600 hover:text-slate-900'
                    }`}
                  >
                    {tabDoc.tabLabel}
                  </button>
                );
              })}
            </div>
          </nav>

          <button
            type="button"
            data-testid="legal-back-home-btn"
            onClick={onBack}
            className="order-2 md:order-3 inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 bg-white text-xs font-semibold text-slate-600 hover:text-slate-900 hover:bg-slate-50 transition-colors cursor-pointer shrink-0"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            <span>Quay lại</span>
          </button>
        </div>
      </header>

      <section className="bg-white border-b border-slate-200/80 shrink-0">
        <div className="max-w-5xl mx-auto px-5 sm:px-8 py-9 sm:py-11 space-y-3">
          <div className="inline-flex items-center px-2.5 py-1 rounded-full bg-teal-50 text-[#007073] border border-teal-200/70 text-[11px] font-semibold">
            Hiệu lực từ {doc.effectiveDate}
          </div>
          <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight text-slate-900">
            {doc.title}
          </h1>
          <p className="text-sm sm:text-[15px] text-slate-500 max-w-2xl leading-relaxed">
            {doc.subtitle}
          </p>
        </div>
      </section>

      <main className="flex-1 w-full max-w-5xl mx-auto px-5 sm:px-8 py-8 sm:py-10 grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
        <aside className="hidden lg:block lg:col-span-3 sticky top-20">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 mb-3 pl-3">
            Mục lục
          </div>
          <nav aria-label="Mục lục tài liệu pháp lý" className="border-l border-slate-200 space-y-0.5">
            {doc.sections.map((section, idx) => {
              const isCurrent = section.id === activeSectionId;
              const num = String(idx + 1).padStart(2, '0');
              return (
                <button
                  key={section.id}
                  type="button"
                  data-testid="legal-toc-item-btn"
                  data-section-id={section.id}
                  onClick={() => scrollToSection(section.id)}
                  className={`w-full text-left pl-3 pr-2 py-1.5 -ml-px border-l-2 text-xs leading-snug transition-colors cursor-pointer ${
                    isCurrent
                      ? 'border-[#008689] text-[#007073] font-semibold'
                      : 'border-transparent text-slate-500 hover:text-slate-900 hover:border-slate-300'
                  }`}
                >
                  <span className="font-mono text-[10px] mr-1.5 opacity-75">{num}</span>
                  <span>{stripLeadingNumber(section.heading)}</span>
                </button>
              );
            })}
          </nav>
        </aside>

        <article className="lg:col-span-9 bg-white rounded-2xl border border-slate-200/80 shadow-sm px-6 sm:px-10 py-2 sm:py-4 divide-y divide-slate-100">
          {doc.sections.map((section, idx) => {
            const num = String(idx + 1).padStart(2, '0');
            return (
              <section
                key={section.id}
                id={`legal-section-${section.id}`}
                className="py-6 sm:py-7 scroll-mt-24 space-y-3.5"
              >
                <div className="flex items-baseline gap-2.5">
                  <span className="font-mono text-xs font-bold text-[#008689] shrink-0">{num}</span>
                  <h2 className="text-[17px] font-bold text-slate-900 tracking-tight">
                    {stripLeadingNumber(section.heading)}
                  </h2>
                </div>
                {section.paragraphs.map((para, pIdx) => (
                  <p key={pIdx} className="text-[14.5px] leading-7 text-slate-600">
                    {para}
                  </p>
                ))}
                {section.bullets && section.bullets.length > 0 && (
                  <ul className="space-y-2.5 pt-0.5">
                    {section.bullets.map((item, bIdx) => (
                      <li key={bIdx} className="flex items-start gap-3">
                        <span className="w-1.5 h-1.5 rounded-full bg-[#008689]/70 mt-2.5 shrink-0" />
                        <span className="text-[14.5px] leading-7 text-slate-600">{item}</span>
                      </li>
                    ))}
                  </ul>
                )}
                {section.callout && (
                  <div className="rounded-xl bg-slate-50 border border-slate-200/70 border-l-2 border-l-[#008689] px-4 py-3 text-[13.5px] text-slate-700 leading-relaxed">
                    {section.callout}
                  </div>
                )}
              </section>
            );
          })}
        </article>
      </main>

      <footer className="border-t border-slate-200/80 bg-white mt-auto shrink-0">
        <div className="max-w-5xl mx-auto px-5 sm:px-8 py-5 flex flex-col sm:flex-row items-center justify-between gap-2 text-xs text-slate-500">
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
