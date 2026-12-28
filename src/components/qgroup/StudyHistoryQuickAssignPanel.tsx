import React, { useEffect, useState } from 'react';
import { BookOpen, FileUp, FolderOpen, Loader2, Sparkles } from 'lucide-react';
import { apiClient, API_BASE } from '../../services/apiClient';
import { UserProfile } from '../../types';
import { StudyExamUploadParserPanel } from './StudyExamUploadParserPanel';

interface StudyHistoryQuickAssignPanelProps {
  groupId: string;
  groupName: string;
  currentUser: UserProfile;
  onSuccess: () => void;
  onCancel: () => void;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export const StudyHistoryQuickAssignPanel: React.FC<StudyHistoryQuickAssignPanelProps> = ({
  groupId,
  groupName,
  currentUser,
  onSuccess,
  onCancel,
  onShowToast,
}) => {
  const [sourceTab, setSourceTab] = useState<'ai' | 'bank' | 'upload'>('ai');
  const [uploadedQuestions, setUploadedQuestions] = useState<any[]>([]);
  const [uploadedDraftId, setUploadedDraftId] = useState<string | null>(null);
  const [documents, setDocuments] = useState<any[]>([]);
  const [savedExams, setSavedExams] = useState<any[]>([]);
  const [loadingLists, setLoadingLists] = useState(false);

  const [selectedDocId, setSelectedDocId] = useState('');
  const [selectedExamId, setSelectedExamId] = useState('');
  const [title, setTitle] = useState(`Đề kiểm tra — ${groupName}`);
  const [prompt, setPrompt] = useState('');
  const [questionCount, setQuestionCount] = useState(10);
  const [mode, setMode] = useState<'mock_exam' | 'practice'>('mock_exam');
  const [durationInput, setDurationInput] = useState('45');
  const [openAt, setOpenAt] = useState('');
  const [closeAt, setCloseAt] = useState('');
  const [resultPolicy, setResultPolicy] = useState<'after_submit' | 'after_close' | 'score_only' | 'hidden'>('after_submit');
  const [essayGradingMode, setEssayGradingMode] = useState<'ai' | 'manual'>('ai');
  const [maxAttempts, setMaxAttempts] = useState<number>(0);
  const [shuffleQuestions, setShuffleQuestions] = useState<boolean>(true);
  const [shuffleOptions, setShuffleOptions] = useState<boolean>(false);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    let active = true;
    const loadSources = async () => {
      setLoadingLists(true);
      try {
        const emailParam = encodeURIComponent(currentUser.email || '');
        const [docRes, examRes] = await Promise.all([
          apiClient.fetch(`${API_BASE}/documents?owner_email=${emailParam}`),
          apiClient.fetch(`${API_BASE}/exams?owner_email=${emailParam}`),
        ]);
        if (!active) return;
        if (docRes.ok) {
          const docData = await docRes.json().catch(() => ({}));
          const docList = Array.isArray(docData) ? docData : docData?.documents || [];
          setDocuments(docList);
          if (docList.length > 0) {
            setSelectedDocId(String(docList[0].id || ''));
          }
        }
        if (examRes.ok) {
          const examData = await examRes.json().catch(() => ({}));
          const examList = Array.isArray(examData) ? examData : examData?.exams || [];
          setSavedExams(examList);
          if (examList.length > 0) {
            setSelectedExamId(String(examList[0].id || ''));
          }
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
  }, [currentUser.email]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim()) {
      onShowToast?.('warning', 'Thiếu tiêu đề', 'Vui lòng nhập tên bài kiểm tra / ôn tập.');
      return;
    }

    const durationMinutes = Math.max(1, Math.min(300, Number(durationInput) || 45));
    setSubmitting(true);

    try {
      let questions: any[] = [];

      if (sourceTab === 'ai') {
        if (!selectedDocId && !prompt.trim()) {
          onShowToast?.('warning', 'Thiếu nguồn sinh đề', 'Vui lòng chọn giáo trình hoặc nhập chủ đề yêu cầu AI sinh câu hỏi.');
          setSubmitting(false);
          return;
        }
        const selectedDoc = documents.find((d) => String(d.id) === selectedDocId);
        const rememberCount = Math.max(1, Math.round(questionCount * 0.3));
        const understandCount = Math.max(1, Math.round(questionCount * 0.4));
        const applyCount = Math.max(1, questionCount - rememberCount - understandCount);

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
            bloomMatrix: {
              remember: rememberCount,
              understand: understandCount,
              apply: applyCount,
              analyze: 0,
            },
            bloom_matrix: {
              remember: rememberCount,
              understand: understandCount,
              apply: applyCount,
              analyze: 0,
            },
            pedagogicalPrompt: prompt.trim() || `Sinh ${questionCount} câu hỏi trọng tâm cho bài "${title.trim()}"`,
            pedagogical_prompt: prompt.trim() || `Sinh ${questionCount} câu hỏi trọng tâm cho bài "${title.trim()}"`,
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
        questions = Array.isArray(genData?.questions) ? genData.questions : [];
      } else if (sourceTab === 'upload') {
        if (uploadedQuestions.length === 0) {
          onShowToast?.('warning', 'Chưa quét đề thi', 'Vui lòng tải lên tệp đề thi và bấm "Quanta Quét & Nhận dạng" trước khi giao bài.');
          setSubmitting(false);
          return;
        }
        questions = uploadedQuestions;
      } else {
        if (!selectedExamId) {
          onShowToast?.('warning', 'Chưa chọn đề', 'Vui lòng chọn một đề thi từ Kho đề đã lưu.');
          setSubmitting(false);
          return;
        }
        const examRes = await apiClient.fetch(`${API_BASE}/exams/${encodeURIComponent(selectedExamId)}`);
        const examData = await examRes.json().catch(() => ({}));
        if (!examRes.ok) {
          throw new Error(examData?.detail || 'Không thể tải nội dung đề thi từ Kho đề.');
        }
        questions = Array.isArray(examData?.questions)
          ? examData.questions
          : Array.isArray(examData?.exam?.questions)
          ? examData.exam.questions
          : [];
      }

      if (questions.length === 0) {
        throw new Error('Không có câu hỏi hợp lệ để giao vào lớp.');
      }

      const openIso = openAt ? new Date(openAt).toISOString() : null;
      const closeIso = closeAt ? new Date(closeAt).toISOString() : null;

      const assignRes = await apiClient.fetch(`${API_BASE}/student/assignments`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          group_ids: [groupId],
          lecturer_email: currentUser.email || '',
          title: title.trim(),
          mode,
          questions,
          open_at: openIso,
          close_at: closeIso,
          duration_minutes: durationMinutes,
          max_attempts: maxAttempts,
          shuffle_questions: shuffleQuestions,
          shuffle_options: shuffleOptions,
          result_policy: resultPolicy,
          essay_grading_mode: essayGradingMode,
          allow_ai_hint: true,
          ...(sourceTab === 'upload' && uploadedDraftId ? { draft_id: uploadedDraftId } : {}),
        }),
      });
      const assignData = await assignRes.json().catch(() => ({}));
      if (!assignRes.ok) {
        const rawDetail = assignData?.detail;
        const msg = Array.isArray(rawDetail)
          ? rawDetail.map((d: any) => d?.msg || '').filter(Boolean).join('; ')
          : typeof rawDetail === 'string'
          ? rawDetail
          : `Không thể giao bài vào lớp (HTTP ${assignRes.status}).`;
        throw new Error(msg);
      }

      onShowToast?.(
        'success',
        'Đã tạo & giao đề vào lớp',
        `"${title.trim()}" (${questions.length} câu) đã được gửi vào kênh #${groupName}.`
      );
      window.dispatchEvent(new CustomEvent('quanta:study-groups-sync'));
      onSuccess();
    } catch (err: any) {
      onShowToast?.('error', 'Không thể tạo/giao đề', err?.message || 'Đã xảy ra lỗi khi sinh hoặc giao đề.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      <div className="grid grid-cols-3 sm:inline-flex items-stretch sm:items-center gap-1 sm:gap-2 p-1 rounded-xl bg-slate-100 w-full sm:w-fit">
        <button
          type="button"
          data-testid="study-history-quick-tab-ai-btn"
          onClick={() => setSourceTab('ai')}
          className={`px-2 py-2 sm:px-3 sm:py-1.5 rounded-lg text-[11px] sm:text-xs font-bold inline-flex flex-col sm:flex-row items-center justify-center gap-1 sm:gap-1.5 text-center leading-tight cursor-pointer transition-colors ${
            sourceTab === 'ai' ? 'bg-white text-[#008689] shadow-sm' : 'text-slate-600 hover:text-slate-900'
          }`}
        >
          <Sparkles className="w-3.5 h-3.5 shrink-0" />
          <span>AI Tự sinh</span>
        </button>
        <button
          type="button"
          data-testid="study-history-quick-tab-bank-btn"
          onClick={() => setSourceTab('bank')}
          className={`px-2 py-2 sm:px-3 sm:py-1.5 rounded-lg text-[11px] sm:text-xs font-bold inline-flex flex-col sm:flex-row items-center justify-center gap-1 sm:gap-1.5 text-center leading-tight cursor-pointer transition-colors ${
            sourceTab === 'bank' ? 'bg-white text-[#008689] shadow-sm' : 'text-slate-600 hover:text-slate-900'
          }`}
        >
          <FolderOpen className="w-3.5 h-3.5 shrink-0" />
          <span>Kho đề ({savedExams.length})</span>
        </button>
        <button
          type="button"
          data-testid="study-history-quick-tab-upload-btn"
          onClick={() => setSourceTab('upload')}
          className={`px-2 py-2 sm:px-3 sm:py-1.5 rounded-lg text-[11px] sm:text-xs font-bold inline-flex flex-col sm:flex-row items-center justify-center gap-1 sm:gap-1.5 text-center leading-tight cursor-pointer transition-colors ${
            sourceTab === 'upload' ? 'bg-white text-[#008689] shadow-sm' : 'text-slate-600 hover:text-slate-900'
          }`}
        >
          <FileUp className="w-3.5 h-3.5 shrink-0" />
          <span>Up đề có sẵn</span>
        </button>
      </div>

      {loadingLists ? (
        <div className="py-6 text-center text-slate-400">
          <Loader2 className="w-4 h-4 animate-spin inline mr-1.5" />
          Đang tải danh sách giáo trình & kho đề...
        </div>
      ) : sourceTab === 'ai' ? (
        <div className="space-y-3 p-4 rounded-xl border border-teal-200 bg-teal-50/30">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div className="sm:col-span-2">
              <label className="block text-[11px] font-bold text-slate-700 mb-1">
                <BookOpen className="w-3.5 h-3.5 inline mr-1 text-[#008689]" />
                Giáo trình nguồn
              </label>
              <select
                data-testid="study-history-quick-doc-select"
                value={selectedDocId}
                onChange={(e) => setSelectedDocId(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs text-slate-800 outline-none focus:border-[#008689]"
              >
                <option value="">-- Sinh tự do theo chủ đề bên dưới --</option>
                {documents.map((doc) => (
                  <option key={doc.id} value={doc.id}>
                    {doc.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-[11px] font-bold text-slate-700 mb-1">Số câu hỏi</label>
              <select
                data-testid="study-history-quick-count-select"
                value={questionCount}
                onChange={(e) => setQuestionCount(Number(e.target.value))}
                className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs font-bold text-slate-800 outline-none focus:border-[#008689]"
              >
                {[5, 10, 15, 20, 30, 40].map((n) => (
                  <option key={n} value={n}>
                    {n} câu
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div>
            <label className="block text-[11px] font-bold text-slate-700 mb-1">Yêu cầu / Chủ đề sinh đề</label>
            <textarea
              data-testid="study-history-quick-prompt-textarea"
              rows={2}
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              placeholder="Ví dụ: Tập trung chương Cấu trúc cây nhị phân, độ khó trung bình - khá..."
              className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs text-slate-800 outline-none focus:border-[#008689] resize-none"
            />
          </div>
        </div>
      ) : sourceTab === 'upload' ? (
        <StudyExamUploadParserPanel
          groupId={groupId}
          questions={uploadedQuestions}
          onShowToast={onShowToast}
          onParsedChange={(qs, detectedTitle, draftId) => {
            setUploadedQuestions(qs);
            if (draftId !== undefined) setUploadedDraftId(draftId);
            if (detectedTitle && title.startsWith('Đề kiểm tra —')) {
              setTitle(detectedTitle);
            }
          }}
        />
      ) : (
        <div className="p-4 rounded-xl border border-slate-200 bg-slate-50/70">
          <label className="block text-[11px] font-bold text-slate-700 mb-1">Chọn đề thi trong Kho đề</label>
          <select
            data-testid="study-history-quick-exam-select"
            value={selectedExamId}
            onChange={(e) => {
              const id = e.target.value;
              setSelectedExamId(id);
              const found = savedExams.find((ex) => String(ex.id) === id);
              if (found?.title) setTitle(found.title);
            }}
            className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs text-slate-800 outline-none focus:border-[#008689]"
          >
            {savedExams.length === 0 ? (
              <option value="">Chưa có đề nào trong Kho đề</option>
            ) : (
              savedExams.map((ex) => (
                <option key={ex.id} value={ex.id}>
                  {ex.title} ({ex.questionCount || ex.questions?.length || 0} câu)
                </option>
              ))
            )}
          </select>
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <div>
          <label className="block text-[11px] font-bold text-slate-700 mb-1">Tên bài kiểm tra / ôn tập</label>
          <input
            type="text"
            data-testid="study-history-quick-title-input"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            required
            className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs text-slate-800 outline-none focus:border-[#008689]"
          />
        </div>
        <div className="grid grid-cols-2 gap-2">
          <div>
            <label className="block text-[11px] font-bold text-slate-700 mb-1">Chế độ</label>
            <select
              data-testid="study-history-quick-mode-select"
              value={mode}
              onChange={(e) => {
                const nextMode = e.target.value as 'mock_exam' | 'practice';
                setMode(nextMode);
                if (nextMode === 'mock_exam' && maxAttempts === 0) {
                  setMaxAttempts(1);
                }
              }}
              className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs font-semibold text-slate-800 outline-none focus:border-[#008689]"
            >
              <option value="mock_exam">Thi thử</option>
              <option value="practice">Ôn tập</option>
            </select>
          </div>
          <div>
            <label className="block text-[11px] font-bold text-slate-700 mb-1">Thời lượng (phút)</label>
            <input
              type="number"
              min={1}
              max={300}
              data-testid="study-history-quick-duration-input"
              value={durationInput}
              onChange={(e) => setDurationInput(e.target.value)}
              onBlur={() => {
                if (!durationInput.trim() || Number(durationInput) < 1) setDurationInput('45');
              }}
              className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs font-bold text-slate-800 outline-none focus:border-[#008689]"
            />
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <div>
          <label className="block text-[11px] font-bold text-slate-700 mb-1">Giờ mở (để trống = mở ngay)</label>
          <input
            type="datetime-local"
            data-testid="study-history-quick-open-input"
            value={openAt}
            onChange={(e) => setOpenAt(e.target.value)}
            className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs text-slate-800 outline-none focus:border-[#008689]"
          />
        </div>
        <div>
          <label className="block text-[11px] font-bold text-slate-700 mb-1">Giờ đóng (tùy chọn)</label>
          <input
            type="datetime-local"
            data-testid="study-history-quick-close-input"
            value={closeAt}
            onChange={(e) => setCloseAt(e.target.value)}
            className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs text-slate-800 outline-none focus:border-[#008689]"
          />
        </div>
        <div>
          <label className="block text-[11px] font-bold text-slate-700 mb-1">Số lần làm (0 = không giới hạn)</label>
          <input
            type="number"
            min={0}
            max={50}
            data-testid="study-history-quick-max-attempts-input"
            value={maxAttempts}
            onChange={(e) => setMaxAttempts(Math.max(0, Number(e.target.value) || 0))}
            className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs font-bold text-slate-800 outline-none focus:border-[#008689]"
          />
        </div>
        <div>
          <label className="block text-[11px] font-bold text-slate-700 mb-1">Chính sách xem điểm</label>
          <select
            data-testid="study-history-quick-policy-select"
            value={resultPolicy}
            onChange={(e) => setResultPolicy(e.target.value as any)}
            className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs text-slate-800 outline-none focus:border-[#008689]"
          >
            <option value="after_submit">Hiện điểm & đáp án ngay</option>
            <option value="score_only">Chỉ hiện điểm, ẩn đáp án</option>
            <option value="after_close">Chỉ hiện sau khi đóng đề</option>
            <option value="hidden">Khóa không cho SV xem điểm</option>
          </select>
        </div>
        <div>
          <label className="block text-[11px] font-bold text-slate-700 mb-1">Chấm câu Tự luận (nếu có)</label>
          <select
            data-testid="study-history-quick-essay-mode-select"
            value={essayGradingMode}
            onChange={(e) => setEssayGradingMode(e.target.value as 'ai' | 'manual')}
            className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs text-slate-800 outline-none focus:border-[#008689]"
          >
            <option value="ai">AI chấm ngay theo tiêu chí</option>
            <option value="manual">Giảng viên tự chấm (ẩn điểm)</option>
          </select>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-4 text-xs text-slate-700">
        <label className="flex items-center gap-1.5 cursor-pointer">
          <input
            type="checkbox"
            data-testid="study-history-quick-shuffle-q-checkbox"
            checked={shuffleQuestions}
            onChange={(e) => setShuffleQuestions(e.target.checked)}
          />
          <span>Trộn thứ tự câu hỏi</span>
        </label>
        <label className="flex items-center gap-1.5 cursor-pointer">
          <input
            type="checkbox"
            data-testid="study-history-quick-shuffle-opt-checkbox"
            checked={shuffleOptions}
            onChange={(e) => setShuffleOptions(e.target.checked)}
          />
          <span>Trộn đáp án A/B/C/D</span>
        </label>
      </div>

      <div className="pt-2 border-t border-slate-100 flex flex-col-reverse sm:flex-row items-stretch sm:items-center justify-end gap-2">
        <button
          type="button"
          data-testid="study-history-quick-cancel-btn"
          onClick={onCancel}
          disabled={submitting}
          className="px-3.5 py-2.5 sm:py-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-xs font-bold text-slate-600 cursor-pointer text-center"
        >
          Hủy
        </button>
        <button
          type="submit"
          data-testid="study-history-quick-submit-btn"
          disabled={submitting}
          className="px-4 py-2.5 sm:py-2 rounded-xl bg-[#008689] hover:bg-[#007375] text-white text-xs font-bold inline-flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-60"
        >
          {submitting && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
          <span>{sourceTab === 'ai' ? 'AI Sinh đề & Giao vào lớp' : 'Giao vào lớp ngay'}</span>
        </button>
      </div>
    </form>
  );
};
