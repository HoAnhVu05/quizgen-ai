import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { UserProfile } from '../../types';
import { canDownloadTextbookDoc } from '../../utils/docDownloadPolicy';
import { normalizeVietnameseLegacyFont } from '../../utils/vietnameseFontUtils';
import { BloomDistribution, DocumentItem } from './aigenTypes';
import { allocateBloomByRatio } from './aigenJobHelpers';
import { PreflightStats } from './PromptGuidanceSection';
import {
  loadPersistedFocusedBook,
  loadPersistedSelectedBooks,
  persistSelectedBooks,
} from './selectedBooksStorage';
import {
  fetchChaptersForBook,
  fetchMyAndSharedDocuments,
  fetchPreflightStatsForBooks,
  resolveSinglePersistedDocument,
} from './aigenDocFetchHelpers';

const DEFAULT_CUSTOM_CHAPTERS = [
  'Chương 1: Tổng quan kiến thức học phần & Khái niệm cốt lõi',
  'Chương 2: Cơ sở lý thuyết và Mô hình phân tích chuyên sâu',
  'Chương 3: Quy trình vận dụng thực tiễn & Bài tập tình huống',
  'Chương 4: Phân tích nâng cao & Đánh giá tổng hợp',
];

interface UseDocumentChaptersLoaderParams {
  apiBase: string;
  currentUser?: UserProfile | null;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
  setBloomDistribution: React.Dispatch<React.SetStateAction<BloomDistribution>>;
}

export function useDocumentChaptersLoader({
  apiBase,
  currentUser,
  onShowToast,
  setBloomDistribution,
}: UseDocumentChaptersLoaderParams) {
  const docsCacheKey = `quizgen_aigen_docs_cache_${currentUser?.id || 'guest'}`;
  const chaptersCacheKey = `quizgen_aigen_chapters_cache_${currentUser?.id || 'guest'}`;

  const initialCachedDocs = useMemo(() => {
    try {
      const raw = sessionStorage.getItem(docsCacheKey);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (parsed && Array.isArray(parsed.my) && Array.isArray(parsed.shared)) {
          return { my: parsed.my as DocumentItem[], shared: parsed.shared as DocumentItem[] };
        }
      }
    } catch {}
    return { my: [] as DocumentItem[], shared: [] as DocumentItem[] };
  }, [docsCacheKey]);

  const [selectedBooks, setSelectedBooks] = useState<string[]>(() => loadPersistedSelectedBooks());
  const [focusedBookId, setFocusedBookId] = useState<string>(() =>
    loadPersistedFocusedBook(loadPersistedSelectedBooks())
  );
  const [resolvedDocsById, setResolvedDocsById] = useState<Record<string, DocumentItem>>({});
  const [selectedChapters, setSelectedChapters] = useState<string[]>([]);
  const [documents, setDocuments] = useState<DocumentItem[]>(() => [...initialCachedDocs.my, ...initialCachedDocs.shared]);
  const [myDocuments, setMyDocuments] = useState<DocumentItem[]>(() => initialCachedDocs.my);
  const [sharedDocuments, setSharedDocuments] = useState<DocumentItem[]>(() => initialCachedDocs.shared);
  const [isLoadingDocuments, setIsLoadingDocuments] = useState<boolean>(
    () => initialCachedDocs.my.length === 0 && initialCachedDocs.shared.length === 0
  );
  const [chaptersByDocument, setChaptersByDocument] = useState<Record<string, string[]>>(() => {
    try { const raw = sessionStorage.getItem(chaptersCacheKey); return raw ? JSON.parse(raw) : {}; } catch { return {}; }
  });
  const inFlightChapterIdsRef = useRef<Set<string>>(new Set());
  const isMountedRef = useRef(true);
  useEffect(() => { isMountedRef.current = true; return () => { isMountedRef.current = false; }; }, []);
  useEffect(() => {
    inFlightChapterIdsRef.current.clear();
    try { const raw = sessionStorage.getItem(chaptersCacheKey); setChaptersByDocument(raw ? JSON.parse(raw) : {}); } catch { setChaptersByDocument({}); }
  }, [chaptersCacheKey]);
  const [chapterSearchQuery, setChapterSearchQuery] = useState('');
  const [preflightStats, setPreflightStats] = useState<PreflightStats | null>(null);
  const [previewDocumentFile, setPreviewDocumentFile] = useState<{
    url: string; name: string; size?: string; type?: string; allowDownload?: boolean;
  } | null>(null);

  const selectedBook = selectedBooks[0] || '';
  const setSelectedBook = useCallback((id: string) => {
    const nextList = id ? [id] : [];
    setSelectedBooks(nextList);
    setFocusedBookId(id || '');
    persistSelectedBooks(nextList, id || '');
  }, []);

  useEffect(() => {
    persistSelectedBooks(selectedBooks, focusedBookId);
  }, [selectedBooks, focusedBookId]);

  const fetchDocuments = useCallback(async () => {
    try {
      const { uniqueMy, uniqueShared, uniqueCombined } = await fetchMyAndSharedDocuments(apiBase, currentUser, docsCacheKey);
      setMyDocuments(uniqueMy);
      setSharedDocuments(uniqueShared);
      setDocuments(uniqueCombined);

      const candidateIds = loadPersistedSelectedBooks();
      if (candidateIds.length > 0) {
        const validIds: string[] = [];
        const resolvedMap: Record<string, DocumentItem> = {};
        for (const candId of candidateIds) {
          if (uniqueCombined.some((d) => d.id === candId)) {
            validIds.push(candId);
            continue;
          }
          const single = await resolveSinglePersistedDocument(apiBase, candId);
          if (single) {
            resolvedMap[single.id] = single;
            validIds.push(single.id);
          }
        }
        if (Object.keys(resolvedMap).length > 0) setResolvedDocsById((prev) => ({ ...prev, ...resolvedMap }));
        if (validIds.length > 0) {
          const nextFocused = loadPersistedFocusedBook(validIds);
          setSelectedBooks(validIds);
          setFocusedBookId(nextFocused);
          persistSelectedBooks(validIds, nextFocused);
        } else if (uniqueMy[0]) setSelectedBook(uniqueMy[0].id);
        else if (uniqueShared[0]) setSelectedBook(uniqueShared[0].id);
        else { setSelectedBook(''); setSelectedChapters([]); }
      } else if (uniqueMy[0]) setSelectedBook(uniqueMy[0].id);
      else if (uniqueShared[0]) setSelectedBook(uniqueShared[0].id);
      else { setSelectedBook(''); setSelectedChapters([]); }

      try {
        const pendingRaw = localStorage.getItem('quizgen_pending_exam_blueprint');
        if (pendingRaw) {
          const bp = JSON.parse(pendingRaw);
          if (bp) {
            const targetDoc = uniqueCombined.find(
              (d) => d.id === bp.documentId || (bp.documentName && d.name.toLowerCase().includes(bp.documentName.toLowerCase()))
            );
            if (targetDoc) {
              setSelectedBook(targetDoc.id);
              localStorage.setItem('quizgen_selected_book_id', targetDoc.id);
            }
            const count = Number(bp.questionCount || 20);
            const ratio = bp.bloomRatio || { know: 30, understand: 40, apply: 20, analyze: 10 };
            setBloomDistribution(allocateBloomByRatio(count, {
              nhanBiet: Number(ratio.know ?? 0), thongHieu: Number(ratio.understand ?? 0),
              vanDung: Number(ratio.apply ?? 0), phanTich: Number(ratio.analyze ?? 0),
            }));
            if (bp.chapter) setSelectedChapters([bp.chapter]);
            onShowToast('info', 'Quanta Butler đã nạp ma trận', `Đã tự động điền cấu hình ${count} câu hỏi.`);
            localStorage.removeItem('quizgen_pending_exam_blueprint');
          }
        }
      } catch {}
    } catch {
      setMyDocuments([]);
      setSharedDocuments([]);
      setDocuments([]);
      setSelectedBook('');
      setSelectedChapters([]);
    } finally {
      setIsLoadingDocuments(false);
    }
  }, [apiBase, currentUser?.id, currentUser?.email, docsCacheKey, setSelectedBook, setBloomDistribution, onShowToast]);

  useEffect(() => {
    void fetchDocuments();
  }, [fetchDocuments]);

  useEffect(() => {
    if (selectedBooks.length === 0) {
      setPreflightStats(null);
      return;
    }
    let cancelled = false;
    setPreflightStats((prev) => ({
      totalChunks: prev?.totalChunks || 0,
      totalChars: prev?.totalChars || 0,
      totalImages: prev?.totalImages || 0,
      estimatedMaxQuestions: prev?.estimatedMaxQuestions || 0,
      loading: true,
    }));
    void fetchPreflightStatsForBooks(apiBase, selectedBooks, selectedChapters).then((stats) => {
      if (!cancelled) setPreflightStats(stats);
    });
    return () => { cancelled = true; };
  }, [selectedBooks, selectedChapters, apiBase]);

  useEffect(() => {
    if (selectedBooks.length === 0) {
      setSelectedChapters([]);
      return;
    }
    const resolveMatchingChapter = (target: string, available: string[]): string | null => {
      if (available.includes(target)) return target;
      const lower = target.trim().toLowerCase();
      return lower ? available.find((av) => av.toLowerCase().includes(lower) || lower.includes(av.toLowerCase())) || null : null;
    };
    const allAvailable = selectedBooks.flatMap((bId) => chaptersByDocument[bId] || []);
    if (allAvailable.length > 0) {
      setSelectedChapters((prev) => {
        const uniqueResolved = Array.from(new Set(prev.map((c) => resolveMatchingChapter(c, allAvailable)).filter((c): c is string => Boolean(c))));
        return uniqueResolved.length > 0 ? uniqueResolved : [allAvailable[0]];
      });
    }
    selectedBooks.forEach((bId) => {
      if (chaptersByDocument[bId]?.length || inFlightChapterIdsRef.current.has(bId)) return;
      inFlightChapterIdsRef.current.add(bId);
      void fetchChaptersForBook(apiBase, bId)
        .then(({ chapters: resolvedList, isFallback }) => {
          if (!isMountedRef.current) return;
          setChaptersByDocument((prev) => {
            const next = { ...prev, [bId]: resolvedList };
            if (!isFallback) {
              try { sessionStorage.setItem(chaptersCacheKey, JSON.stringify(next)); } catch {}
            }
            return next;
          });
          setSelectedChapters((prev) => {
            const matched = prev.map((c) => resolveMatchingChapter(c, resolvedList)).filter((c): c is string => Boolean(c));
            if (matched.length > 0) {
              return Array.from(new Set([...prev.filter((c) => !resolveMatchingChapter(c, resolvedList)), ...matched]));
            }
            return prev.length > 0 ? prev : [resolvedList[0]];
          });
        })
        .finally(() => {
          inFlightChapterIdsRef.current.delete(bId);
        });
    });
  }, [selectedBooks, apiBase, chaptersByDocument, chaptersCacheKey]);

  const selectedDocument = useMemo(
    () =>
      resolvedDocsById[selectedBook] ||
      myDocuments.find((doc) => doc.id === selectedBook) ||
      sharedDocuments.find((doc) => doc.id === selectedBook) ||
      documents.find((doc) => doc.id === selectedBook) ||
      null,
    [resolvedDocsById, myDocuments, sharedDocuments, documents, selectedBook]
  );

  useEffect(() => {
    if (!selectedDocument) return;
    try {
      localStorage.setItem('quizgen_selected_book_id', selectedDocument.id);
      localStorage.setItem('quizgen_selected_book_name', selectedDocument.name);
      localStorage.setItem('quizgen_selected_book_pages', String(selectedDocument.totalPages || 120));
      window.dispatchEvent(new CustomEvent('quizgen_book_selected', { detail: { id: selectedDocument.id, name: selectedDocument.name, totalPages: selectedDocument.totalPages } }));
    } catch {}
  }, [selectedDocument]);

  const chaptersList = useMemo(() => {
    if (selectedBooks.length === 0) return [];
    const set = new Set<string>();
    selectedBooks.forEach((bId) => (chaptersByDocument[bId] || DEFAULT_CUSTOM_CHAPTERS).forEach((ch) => set.add(normalizeVietnameseLegacyFont(ch))));
    return Array.from(set);
  }, [selectedBooks, chaptersByDocument]);

  const chaptersGroupedByDocument = useMemo(
    () =>
      selectedBooks.map((bId) => {
        const doc = resolvedDocsById[bId] || documents.find((d) => d.id === bId) || myDocuments.find((d) => d.id === bId) || sharedDocuments.find((d) => d.id === bId);
        return {
          documentId: bId,
          documentName: doc?.name || bId,
          chapters: (chaptersByDocument[bId] || DEFAULT_CUSTOM_CHAPTERS).map((ch) => normalizeVietnameseLegacyFont(ch)),
        };
      }),
    [selectedBooks, resolvedDocsById, documents, myDocuments, sharedDocuments, chaptersByDocument]
  );

  const filteredChapters = useMemo(() => {
    if (!chapterSearchQuery.trim()) return chaptersList;
    const q = chapterSearchQuery.toLowerCase();
    return chaptersList.filter((ch) => ch.toLowerCase().includes(q));
  }, [chaptersList, chapterSearchQuery]);

  const handleSelectBook = (doc: DocumentItem) => {
    setResolvedDocsById((prev) => ({ ...prev, [doc.id]: doc }));
    const targetLineage = doc.lineageId || doc.id;
    const allKnown = [...Object.values(resolvedDocsById), ...myDocuments, ...sharedDocuments, ...documents];
    const existingSameLineage = selectedBooks.find((bId) => {
      const d = allKnown.find((item) => item.id === bId);
      return d && (d.lineageId || d.id) === targetLineage && bId !== doc.id;
    });
    const nextList = existingSameLineage
      ? selectedBooks.map((bId) => (bId === existingSameLineage ? doc.id : bId))
      : selectedBooks.includes(doc.id)
      ? selectedBooks
      : [...selectedBooks, doc.id];
    setSelectedBooks(nextList);
    persistSelectedBooks(nextList, doc.id);
    setFocusedBookId(doc.id);
    const available = chaptersByDocument[doc.id] || [];
    if (existingSameLineage) {
      const oldChapters = new Set(chaptersByDocument[existingSameLineage] || []);
      const otherChapters = new Set(
        selectedBooks.filter((bId) => bId !== existingSameLineage).flatMap((bId) => chaptersByDocument[bId] || [])
      );
      setSelectedChapters((prev) => {
        const kept = prev.filter((ch) => !oldChapters.has(ch) || otherChapters.has(ch));
        return available.length > 0 ? Array.from(new Set([...kept, available[0]])) : kept;
      });
    } else if (available.length > 0) {
      setSelectedChapters((prev) => Array.from(new Set([...prev, available[0]])));
    }
    onShowToast('success', 'Đã chọn giáo trình', `Đã áp dụng giáo trình "${doc.name}".`);
  };

  const handleSwitchBookVersion = (oldBookId: string, nextDoc: DocumentItem) => {
    setResolvedDocsById((prev) => ({ ...prev, [nextDoc.id]: nextDoc }));
    setSelectedBooks((prev) => prev.map((id) => (id === oldBookId ? nextDoc.id : id)));
    setFocusedBookId(nextDoc.id);
    try {
      if (selectedBooks[0] === oldBookId || localStorage.getItem('quizgen_selected_book_id') === oldBookId) {
        localStorage.setItem('quizgen_selected_book_id', nextDoc.id);
        localStorage.setItem('quizgen_selected_book_name', nextDoc.name);
      }
    } catch {}
    const oldChapters = new Set(chaptersByDocument[oldBookId] || []);
    const otherChapters = new Set(selectedBooks.filter((bId) => bId !== oldBookId).flatMap((bId) => chaptersByDocument[bId] || []));
    const nextChapters = chaptersByDocument[nextDoc.id] || [];
    if (oldChapters.size > 0) {
      setSelectedChapters((prev) => {
        const kept = prev.filter((ch) => !oldChapters.has(ch) || otherChapters.has(ch));
        return nextChapters.length > 0 ? Array.from(new Set([...kept, nextChapters[0]])) : kept;
      });
    }
    onShowToast('info', `Đã chuyển sang phiên bản v${nextDoc.versionNumber || 1}`, `Giáo trình "${nextDoc.name}" đã được cập nhật.`);
  };

  const handleRemoveBook = (bId: string) => {
    const removedChapters = new Set(chaptersByDocument[bId] || []);
    const remainingBooks = selectedBooks.filter((id) => id !== bId);
    const stillUsedChapters = new Set(remainingBooks.flatMap((id) => chaptersByDocument[id] || []));
    const nextFocused = focusedBookId === bId ? remainingBooks[0] || '' : focusedBookId;
    setSelectedBooks(remainingBooks);
    setFocusedBookId(nextFocused);
    persistSelectedBooks(remainingBooks, nextFocused);
    setSelectedChapters((prev) => prev.filter((ch) => !removedChapters.has(ch) || stillUsedChapters.has(ch)));
  };

  const handleViewOriginalDocument = (docIdOverride?: string) => {
    const targetId = docIdOverride || focusedBookId || selectedBook;
    if (!targetId) {
      onShowToast('warning', 'Chưa chọn giáo trình', 'Vui lòng chọn một giáo trình trước khi xem tập gốc.');
      return;
    }
    const targetDoc =
      resolvedDocsById[targetId] ||
      myDocuments.find((d) => d.id === targetId) ||
      sharedDocuments.find((d) => d.id === targetId) ||
      documents.find((d) => d.id === targetId) ||
      selectedDocument;
    const docName = targetDoc?.name || targetId;
    const isWord = docName.toLowerCase().endsWith('.docx') || docName.toLowerCase().endsWith('.doc');
    const isPdf = docName.toLowerCase().endsWith('.pdf');
    const isOwned = typeof targetDoc?.isOwner === 'boolean'
      ? targetDoc.isOwner
      : myDocuments.some((d) => d.id === targetId);
    setPreviewDocumentFile({
      url: `${apiBase}/documents/documents/${encodeURIComponent(targetId)}/download?inline=true`,
      name: docName,
      size: targetDoc?.totalPages ? `${targetDoc.totalPages} trang` : undefined,
      type: isPdf ? 'pdf' : isWord ? 'docx' : 'file',
      allowDownload: canDownloadTextbookDoc({ ...targetDoc, isOwner: isOwned }, currentUser),
    });
  };

  return {
    selectedBook, setSelectedBook, selectedBooks, focusedBookId, setFocusedBookId,
    resolvedDocsById, documents, myDocuments, sharedDocuments, selectedDocument,
    isLoadingDocuments, chaptersByDocument, setChaptersByDocument,
    chaptersList, chaptersGroupedByDocument, filteredChapters,
    selectedChapters, setSelectedChapters, chapterSearchQuery, setChapterSearchQuery,
    preflightStats, previewDocumentFile, setPreviewDocumentFile,
    handleSelectBook, handleSwitchBookVersion, handleRemoveBook,
    handleToggleChapter: (ch: string) => setSelectedChapters((prev) => (prev.includes(ch) ? prev.filter((c) => c !== ch) : [...prev, ch])),
    handleToggleChaptersBatch: (chapters: string[], selectAll: boolean) =>
      setSelectedChapters((prev) => (selectAll ? Array.from(new Set([...prev, ...chapters])) : prev.filter((c) => !chapters.includes(c)))),
    handleSelectAllChapters: (selectAll: boolean) => setSelectedChapters(selectAll ? [...chaptersList] : []),
    handleViewOriginalDocument,
  };
}
