import apiClient from '../../services/apiClient';
import { normalizeAllowlistedAscii } from '../../utils/safeStorageValue';
import { normalizeVietnameseLegacyFont } from '../../utils/vietnameseFontUtils';
import { UserProfile } from '../../types';
import { DocumentItem } from './aigenTypes';
import { PreflightStats } from './PromptGuidanceSection';

const mapDoc = (item: any, isShared: boolean): DocumentItem => ({
  id: String(item.id),
  name: String(item.name || item.title || 'Tài liệu giáo trình'),
  status: 'ready',
  totalPages: Number(item.totalPages ?? item.total_pages ?? 120),
  chaptersCount: Number(item.chaptersCount ?? item.chapters_count ?? 4),
  isShared,
  isOwner: typeof (item.isOwner ?? item.is_owner) === 'boolean' ? Boolean(item.isOwner ?? item.is_owner) : undefined,
  userId: item.userId || item.user_id || undefined,
  lineageId: item.lineageId || item.lineage_id || String(item.id),
  versionNumber: Number(item.versionNumber ?? item.version_number ?? 1),
  versionCount: Number(item.versionCount ?? item.version_count ?? 1),
  isActiveVersion: item.isActiveVersion ?? item.is_active_version ?? true,
});

const dedupeDocs = (list: DocumentItem[]) =>
  list.filter((doc, index, self) => index === self.findIndex((d) => d.id === doc.id));

export async function fetchMyAndSharedDocuments(
  apiBase: string,
  currentUser: UserProfile | null | undefined,
  docsCacheKey: string
): Promise<{ uniqueMy: DocumentItem[]; uniqueShared: DocumentItem[]; uniqueCombined: DocumentItem[] }> {
  let myDocsList: any[] = [];
  let myApiOk = false;
  try {
    const myRes = await apiClient.fetch(
      `${apiBase}/documents/documents?scope=my${currentUser?.id ? `&user_id=${encodeURIComponent(currentUser.id)}` : ''}${currentUser?.email ? `&email=${encodeURIComponent(currentUser.email)}` : ''}`
    );
    if (myRes.ok) {
      const payload = await myRes.json();
      if (Array.isArray(payload)) {
        myDocsList = payload;
        myApiOk = true;
      }
    }
  } catch {}

  let localUploadedDocs: any[] = [];
  const userStorageKey = currentUser?.id ? `quizgen_uploaded_documents_${currentUser.id}` : 'quizgen_uploaded_documents';
  if (!myApiOk) {
    try {
      const rawLocal = localStorage.getItem(userStorageKey);
      if (rawLocal) {
        localUploadedDocs = JSON.parse(rawLocal).filter(
          (d: any) => d && d.id !== 'doc-kinh-te-vi-mo-2025' && d.id !== 'doc-tri-tue-nhan-tao-2026'
        );
      }
    } catch {}
  }

  const uniqueMy = dedupeDocs(
    (myApiOk ? myDocsList : localUploadedDocs)
      .filter((item: any) => item && (item.status === 'ready' || !item.status))
      .map((item: any) => mapDoc(item, false))
  );
  if (myApiOk) {
    try {
      localStorage.setItem(userStorageKey, JSON.stringify(uniqueMy.slice(0, 20)));
    } catch {}
  }

  let sharedDocsList: any[] = [];
  try {
    const sharedRes = await apiClient.fetch(`${apiBase}/documents/documents?scope=shared`);
    if (sharedRes.ok) {
      const payload = await sharedRes.json();
      if (Array.isArray(payload)) sharedDocsList = payload;
    }
  } catch {}

  const uniqueShared = dedupeDocs(
    sharedDocsList
      .filter((item: any) => item && (item.status === 'ready' || !item.status))
      .map((item: any) => mapDoc(item, true))
  );
  const uniqueCombined = dedupeDocs([...uniqueMy, ...uniqueShared]);
  try {
    sessionStorage.setItem(docsCacheKey, JSON.stringify({ my: uniqueMy, shared: uniqueShared }));
  } catch {}
  return { uniqueMy, uniqueShared, uniqueCombined };
}

export async function resolveSinglePersistedDocument(apiBase: string, candId: string): Promise<DocumentItem | null> {
  try {
    const singleRes = await apiClient.fetch(`${apiBase}/documents/documents/${encodeURIComponent(candId)}`);
    if (!singleRes.ok) return null;
    const dJson = await singleRes.json();
    if (!dJson?.id) return null;
    return {
      ...mapDoc(dJson, Boolean(dJson.isShared ?? dJson.is_shared)),
      totalPages: Number(dJson.totalPages ?? dJson.total_pages ?? 0),
      chaptersCount: Number(dJson.chaptersCount ?? dJson.chapters_count ?? 0),
      versionCount: Math.max(1, Number(dJson.versionCount ?? dJson.version_count ?? 1)),
      isActiveVersion: Boolean(dJson.isActiveVersion ?? dJson.is_active_version ?? false),
    };
  } catch {
    return null;
  }
}

export async function fetchPreflightStatsForBooks(
  apiBase: string,
  selectedBooks: string[],
  selectedChapters: string[]
): Promise<PreflightStats | null> {
  const results = await Promise.all(
    selectedBooks.map(async (bId) => {
      try {
        const safeBookId = normalizeAllowlistedAscii(bId, 128);
        if (!safeBookId) return null;
        const url = new URL(`${apiBase}/documents/documents/${safeBookId}/preflight`, window.location.origin);
        if (selectedChapters.length > 0) url.searchParams.set('chapters', selectedChapters.join('||'));
        const res = await apiClient.fetch(url.toString());
        if (res.ok) return await res.json();
      } catch {}
      return null;
    })
  );
  const valid = results.filter(Boolean);
  if (valid.length === 0) return null;
  const totalChunks = valid.reduce((s, r) => s + Number(r.totalChunks || 0), 0);
  const totalChars = valid.reduce((s, r) => s + Number(r.totalChars || 0), 0);
  const totalImages = valid.reduce((s, r) => s + Number(r.totalImages || 0), 0);
  const estimatedMaxQuestions = Math.min(80, valid.reduce((s, r) => s + Number(r.estimatedMaxQuestions || 0), 0));
  return {
    totalChunks,
    totalChars,
    totalImages,
    estimatedMaxQuestions,
    status: totalChunks === 0 ? 'empty' : totalChars < 1500 ? 'low_context' : 'ok',
    loading: false,
  };
}

export async function fetchChaptersForBook(
  apiBase: string,
  bookId: string
): Promise<{ chapters: string[]; isFallback: boolean }> {
  try {
    const safeBookId = encodeURIComponent(bookId);
    let res = await apiClient.fetch(`${apiBase}/documents/documents/${safeBookId}`);
    if (!res.ok) res = await apiClient.fetch(`${apiBase}/documents/${safeBookId}`);
    if (!res.ok) return { chapters: ['Toàn bộ nội dung tài liệu'], isFallback: true };
    const detail = await res.json();
    const rawChapters = Array.isArray(detail?.chapters) ? detail.chapters.filter(Boolean) : [];
    return rawChapters.length > 0
      ? { chapters: rawChapters.map((c: string) => normalizeVietnameseLegacyFont(c)), isFallback: false }
      : { chapters: ['Toàn bộ nội dung tài liệu'], isFallback: false };
  } catch {
    return { chapters: ['Toàn bộ nội dung tài liệu'], isFallback: true };
  }
}
