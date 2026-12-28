import { useEffect, useState } from 'react';
import { apiClient, API_BASE } from '../../services/apiClient';

export function useStudyQuickAssignSources(ownerEmail: string) {
  const [documents, setDocuments] = useState<any[]>([]);
  const [savedExams, setSavedExams] = useState<any[]>([]);
  const [loadingLists, setLoadingLists] = useState(false);
  const [selectedDocId, setSelectedDocId] = useState('');
  const [selectedExamId, setSelectedExamId] = useState('');

  useEffect(() => {
    let active = true;
    const loadSources = async () => {
      setLoadingLists(true);
      try {
        const emailParam = encodeURIComponent(ownerEmail || '');
        const [docRes, examRes] = await Promise.all([
          apiClient.fetch(`${API_BASE}/documents?owner_email=${emailParam}`),
          apiClient.fetch(`${API_BASE}/exams?owner_email=${emailParam}`),
        ]);
        if (!active) return;
        if (docRes.ok) {
          const docData = await docRes.json().catch(() => ({}));
          const docList = Array.isArray(docData) ? docData : docData?.documents || [];
          setDocuments(docList);
          if (docList.length > 0) setSelectedDocId(String(docList[0].id || ''));
        }
        if (examRes.ok) {
          const examData = await examRes.json().catch(() => ({}));
          const examList = Array.isArray(examData) ? examData : examData?.exams || [];
          setSavedExams(examList);
          if (examList.length > 0) setSelectedExamId(String(examList[0].id || ''));
        }
      } catch {
        // ignore silent load errors
      } finally {
        if (active) setLoadingLists(false);
      }
    };
    void loadSources();
    return () => {
      active = false;
    };
  }, [ownerEmail]);

  return {
    documents,
    savedExams,
    loadingLists,
    selectedDocId,
    setSelectedDocId,
    selectedExamId,
    setSelectedExamId,
  };
}

export async function fetchQuickAssignQuestions(params: {
  sourceTab: 'ai' | 'bank';
  selectedDocId: string;
  selectedExamId: string;
  documents: any[];
  questionCount: number;
  prompt: string;
  title: string;
}): Promise<any[]> {
  const { sourceTab, selectedDocId, selectedExamId, documents, questionCount, prompt, title } = params;
  if (sourceTab === 'ai') {
    const selectedDoc = documents.find((d) => String(d.id) === selectedDocId);
    const rememberCount = Math.max(1, Math.round(questionCount * 0.3));
    const understandCount = Math.max(1, Math.round(questionCount * 0.4));
    const applyCount = Math.max(1, questionCount - rememberCount - understandCount);
    const bloom = { remember: rememberCount, understand: understandCount, apply: applyCount, analyze: 0 };
    const pedPrompt = prompt.trim() || `Sinh ${questionCount} câu hỏi trọng tâm cho bài "${title.trim()}"`;
    const genRes = await apiClient.fetch(`${API_BASE}/ai/generate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        documentId: selectedDocId || 'custom-topic',
        document_id: selectedDocId || 'custom-topic',
        documentIds: selectedDocId ? [selectedDocId] : [],
        document_ids: selectedDocId ? [selectedDocId] : [],
        documentName: selectedDoc?.name || title.trim(),
        document_name: selectedDoc?.name || title.trim(),
        chapters: [],
        bloomMatrix: bloom,
        bloom_matrix: bloom,
        pedagogicalPrompt: pedPrompt,
        pedagogical_prompt: pedPrompt,
        domain: 'auto',
      }),
    });
    const genData = await genRes.json().catch(() => ({}));
    if (!genRes.ok) {
      throw new Error(
        typeof genData?.detail === 'string'
          ? genData.detail
          : genData?.detail?.message || genData?.message || `Không thể sinh đề AI (HTTP ${genRes.status}).`
      );
    }
    return Array.isArray(genData?.questions) ? genData.questions : [];
  }

  const examRes = await apiClient.fetch(`${API_BASE}/exams/${encodeURIComponent(selectedExamId)}`);
  const examData = await examRes.json().catch(() => ({}));
  if (!examRes.ok) {
    throw new Error(examData?.detail || 'Không thể tải nội dung đề thi từ Kho đề.');
  }
  return Array.isArray(examData?.questions)
    ? examData.questions
    : Array.isArray(examData?.exam?.questions)
    ? examData.exam.questions
    : [];
}
