import { useEffect, useRef } from 'react';
import { BloomRatioPct, ExamBlueprint } from '../../types/examBlueprint';
import { useQuantaAction } from '../../hooks/useQuantaAction';
import { BloomDistribution, DocumentItem } from './aigenTypes';
import { allocateBloomByRatio } from './aigenJobHelpers';
import { buildCustomBlueprintFromSpec } from './blueprintSpecBuilder';

interface PendingCfg {
  bookId?: string;
  bookName?: string;
  chapter?: string;
  bloomDistribution?: BloomDistribution;
  pedagogicalPrompt?: string;
  blueprint?: ExamBlueprint;
  domain?: string;
  expiresAt: number;
}

interface UseAIGenQuantaBridgeParams {
  documents: DocumentItem[];
  myDocuments: DocumentItem[];
  sharedDocuments: DocumentItem[];
  selectedBook: string;
  selectedBooks: string[];
  selectedDocument: DocumentItem | null;
  selectedChapters: string[];
  chaptersByDocument: Record<string, string[]>;
  bloomDistribution: BloomDistribution;
  totalQuestions: number;
  pedagogicalPrompt: string;
  isCustomBlueprint: boolean;
  blueprint: ExamBlueprint;
  setActiveMainTab: (tab: 'generate' | 'history') => void;
  setSelectedBook: (id: string) => void;
  setSelectedChapters: (chapters: string[]) => void;
  setBloomDistribution: React.Dispatch<React.SetStateAction<BloomDistribution>>;
  setDefaultBloomRatio: (ratio: BloomRatioPct) => void;
  setPedagogicalPrompt?: (prompt: string) => void;
  setSelectedDomain: (domain: string) => void;
  setBlueprint: (bp: ExamBlueprint) => void;
  setIsCustomBlueprint: (custom: boolean) => void;
  pendingQuantaGenConfigRef: React.MutableRefObject<PendingCfg | null>;
  onStartGenerate: (payload?: any) => Promise<void>;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
}

export function useAIGenQuantaBridge(p: UseAIGenQuantaBridgeParams) {
  const onStartGenerateRef = useRef(p.onStartGenerate);
  onStartGenerateRef.current = p.onStartGenerate;

  useEffect(() => {
    const handleApplyBlueprint = (e: any) => {
      const bp = e.detail;
      if (!bp) return;
      p.setActiveMainTab('generate');
      let matchedDocId = '';
      let matchedDocName = '';
      if (bp.documentId || bp.documentName) {
        const allAvailable = [...p.documents, ...p.myDocuments, ...p.sharedDocuments];
        const targetDoc = allAvailable.find(
          (d) =>
            (bp.documentId && d.id === bp.documentId) ||
            (bp.documentName &&
              (d.name.toLowerCase().includes(bp.documentName.toLowerCase()) ||
                bp.documentName.toLowerCase().includes(d.name.toLowerCase()) ||
                d.id === bp.documentName))
        );
        if (targetDoc) {
          matchedDocId = targetDoc.id;
          matchedDocName = targetDoc.name;
          p.setSelectedBook(targetDoc.id);
          try {
            localStorage.setItem('quizgen_selected_book_id', targetDoc.id);
            localStorage.setItem('quizgen_selected_book_name', targetDoc.name);
            localStorage.setItem('quizgen_selected_book_pages', String(targetDoc.totalPages || 120));
          } catch {}
        } else if (bp.documentId) {
          matchedDocId = bp.documentId;
          matchedDocName = bp.documentName || '';
          p.setSelectedBook(bp.documentId);
          try {
            localStorage.setItem('quizgen_selected_book_id', bp.documentId);
            if (bp.documentName) localStorage.setItem('quizgen_selected_book_name', bp.documentName);
          } catch {}
        }
      }

      const count = Number(bp.questionCount || 20);
      const ratio = bp.bloomRatio || { know: 30, understand: 40, apply: 20, analyze: 10 };
      const allocatedBloom = allocateBloomByRatio(count, {
        nhanBiet: Number(ratio.know ?? 0),
        thongHieu: Number(ratio.understand ?? 0),
        vanDung: Number(ratio.apply ?? 0),
        phanTich: Number(ratio.analyze ?? 0),
      });
      const { nhanBiet: nb, thongHieu: th, vanDung: vd, phanTich: vdc } = allocatedBloom;
      p.setBloomDistribution(allocatedBloom);

      const resolvedRatioPct: BloomRatioPct = {
        nhanBiet: Number(ratio.know ?? 0),
        thongHieu: Number(ratio.understand ?? 0),
        vanDung: Number(ratio.apply ?? 0),
        phanTich: Number(ratio.analyze ?? 0),
      };
      if (bp.bloomRatio) p.setDefaultBloomRatio(resolvedRatioPct);
      if (typeof bp.pedagogicalPrompt === 'string') p.setPedagogicalPrompt?.(bp.pedagogicalPrompt);
      if (typeof bp.domain === 'string' && bp.domain.trim()) p.setSelectedDomain(bp.domain.trim());

      const customBpToApply = buildCustomBlueprintFromSpec(bp, p.blueprint, resolvedRatioPct, count);
      if (customBpToApply) {
        p.setBlueprint(customBpToApply);
        p.setIsCustomBlueprint(true);
      } else {
        p.setIsCustomBlueprint(false);
      }

      const resolvedBookId = matchedDocId || bp.documentId || '';
      p.pendingQuantaGenConfigRef.current = {
        bookId: resolvedBookId || undefined,
        bookName: matchedDocName || bp.documentName || undefined,
        chapter: bp.chapter && bp.chapter !== 'Toàn bộ giáo trình' ? String(bp.chapter) : undefined,
        bloomDistribution: { nhanBiet: nb, thongHieu: th, vanDung: vd, phanTich: vdc },
        pedagogicalPrompt: typeof bp.pedagogicalPrompt === 'string' ? bp.pedagogicalPrompt : undefined,
        ...(customBpToApply ? { blueprint: customBpToApply } : {}),
        ...(typeof bp.domain === 'string' && bp.domain.trim() ? { domain: bp.domain.trim() } : {}),
        expiresAt: Date.now() + 8000,
      };

      if (bp.chapter && bp.chapter !== 'Toàn bộ giáo trình') {
        p.setSelectedChapters([bp.chapter]);
      } else if (resolvedBookId) {
        const knownChs = p.chaptersByDocument[resolvedBookId];
        if (knownChs?.length) p.setSelectedChapters([...knownChs]);
        else if (resolvedBookId !== p.selectedBook) p.setSelectedChapters([]);
      }
      p.onShowToast('success', 'Quanta đã nạp cấu hình đề thi!', `Đã tự động điền cấu hình ma trận ${count} câu hỏi.`);
    };

    window.addEventListener('quizgen_apply_blueprint', handleApplyBlueprint);
    return () => window.removeEventListener('quizgen_apply_blueprint', handleApplyBlueprint);
  }, [p.documents, p.myDocuments, p.sharedDocuments, p.blueprint, p.chaptersByDocument, p.selectedBook, p.onShowToast]);

  useQuantaAction(
    'SET_BLOOM_MATRIX',
    (payload) => {
      if (!payload || typeof payload !== 'object') return;
      p.setBloomDistribution((prev) => ({
        nhanBiet: typeof payload.nhanBiet === 'number' ? payload.nhanBiet : typeof payload.remember === 'number' ? payload.remember : prev.nhanBiet,
        thongHieu: typeof payload.thongHieu === 'number' ? payload.thongHieu : typeof payload.understand === 'number' ? payload.understand : prev.thongHieu,
        vanDung: typeof payload.vanDung === 'number' ? payload.vanDung : typeof payload.apply === 'number' ? payload.apply : prev.vanDung,
        phanTich: typeof payload.phanTich === 'number' ? payload.phanTich : typeof payload.analyze === 'number' ? payload.analyze : prev.phanTich,
      }));
      p.onShowToast('info', 'Quanta Bàn tay ảo', 'Đã cập nhật tỷ lệ ma trận Bloom theo yêu cầu.');
    },
    [p.onShowToast]
  );

  useQuantaAction(
    'TRIGGER_GENERATE',
    (payload) => void onStartGenerateRef.current(payload),
    [p.selectedChapters, p.totalQuestions, p.selectedBook, p.selectedBooks, p.selectedDocument, p.bloomDistribution, p.pedagogicalPrompt, p.isCustomBlueprint, p.blueprint, p.chaptersByDocument]
  );
}
