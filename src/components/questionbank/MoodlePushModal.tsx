import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { CheckCircle2, Loader2, UploadCloud, X } from 'lucide-react';
import { Question } from '../../types';
import { ExamStandardMode } from '../../types/examBlueprint';
import apiClient, { API_BASE } from '../../services/apiClient';
import { AccessibleModal } from '../common/AccessibleModal';
import { normalizeAllowlistedAscii } from '../../utils/safeStorageValue';
import { getInstitutionKey, LinkedMoodleInstitution, LinkedMoodleSession, MoodleConnectionForm } from './MoodleConnectionForm';

const MOODLE_URL_STORAGE_KEY = 'quizgen_moodle_url';
const MOODLE_SESSION_STORAGE_KEY = 'quizgen_moodle_session_token';

export function resolveDefaultMoodleUrl(hostname?: string): string {
  const host = typeof hostname === 'string' ? hostname : typeof window !== 'undefined' ? window.location.hostname : '';
  return ['localhost', '127.0.0.1'].includes(host.toLowerCase()) ? 'http://localhost:8088' : '';
}

function normalizeUrlCompare(raw: string): string { return String(raw || '').trim().replace(/\/+$/, '').toLowerCase(); }
function findInstitutionKeyByUrl(list: LinkedMoodleInstitution[], rawUrl: string): string {
  const norm = normalizeUrlCompare(rawUrl);
  const match = norm ? list.find((i) => normalizeUrlCompare(i.moodleUrl) === norm) : undefined;
  return match ? getInstitutionKey(match) : '__custom__';
}

interface MoodleCategory { id: number; name: string; }
interface MoodleCourse { id: number; shortname: string; fullname: string; categories: MoodleCategory[]; }

interface MoodlePushModalProps {
  isOpen: boolean; onClose: () => void; examTitle: string; subjectName: string;
  examStandard?: ExamStandardMode; questions: Question[];
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
}

function readLegacyMoodleSession(): LinkedMoodleSession | null {
  try {
    const raw = sessionStorage.getItem(MOODLE_SESSION_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (parsed?.wsToken && parsed?.moodleUrl) {
      return {
        moodleUrl: String(parsed.moodleUrl),
        institutionName: String(parsed.institutionName || 'LMS / Moodle'),
        wsToken: String(parsed.wsToken),
        username: parsed.username ? String(parsed.username) : undefined,
        authMethod: 'sso',
      };
    }
  } catch { /* ignore storage errors */ }
  return null;
}

const readSavedUrlHint = (): string => {
  try {
    const clean = normalizeAllowlistedAscii(localStorage.getItem(MOODLE_URL_STORAGE_KEY) || '', 512);
    return clean.startsWith('http://') || clean.startsWith('https://') ? clean : '';
  } catch { return ''; }
};
const clearLegacyMoodleSession = () => { try { sessionStorage.removeItem(MOODLE_SESSION_STORAGE_KEY); } catch { /* ignore */ } };
const saveMoodleUrlHint = (url: string) => { try { localStorage.setItem(MOODLE_URL_STORAGE_KEY, normalizeAllowlistedAscii(url, 512)); } catch { /* ignore */ } };
const toLinkedSession = (conn: any, fallbackUrl: string): LinkedMoodleSession | null =>
  !conn?.connected && !conn?.moodleUrl ? null : {
    moodleUrl: String(conn.moodleUrl || fallbackUrl),
    institutionName: String(conn.institutionName || 'LMS / Moodle'),
    username: conn.username ? String(conn.username) : undefined,
    authMethod: conn.authMethod ? String(conn.authMethod) : undefined,
  };

export const MoodlePushModal: React.FC<MoodlePushModalProps> = ({
  isOpen, onClose, examTitle, subjectName, examStandard, questions, onShowToast,
}) => {
  const [moodleUrl, setMoodleUrl] = useState(() => resolveDefaultMoodleUrl());
  const [wsToken, setWsToken] = useState('');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [authMode, setAuthMode] = useState<'credentials' | 'token'>('credentials');
  const [institutions, setInstitutions] = useState<LinkedMoodleInstitution[]>([]);
  const [selectedInstKey, setSelectedInstKey] = useState('__custom__');
  const [linkedSession, setLinkedSession] = useState<LinkedMoodleSession | null>(null);
  const [isSwitching, setIsSwitching] = useState(false);
  const [courses, setCourses] = useState<MoodleCourse[]>([]);
  const [selectedCourseId, setSelectedCourseId] = useState<number>(0);
  const [selectedCategoryId, setSelectedCategoryId] = useState<number>(0);
  const [trueFalseMode, setTrueFalseMode] = useState<'cloze' | 'split'>('cloze');
  const [includeExplanation, setIncludeExplanation] = useState(true);
  const [loadingCourses, setLoadingCourses] = useState(false);
  const [unlinking, setUnlinking] = useState(false);
  const [pushing, setPushing] = useState(false);
  const [pushResult, setPushResult] = useState<{ importedCount: number; courseId: number; categoryId: number } | null>(null);

  const onShowToastRef = useRef(onShowToast);
  onShowToastRef.current = onShowToast;

  const selectedInstitutionName = useMemo(
    () => (selectedInstKey !== '__custom__' ? institutions.find((i) => getInstitutionKey(i) === selectedInstKey)?.name : undefined),
    [institutions, selectedInstKey],
  );

  const applyCourses = useCallback((list: MoodleCourse[], silentToast = false) => {
    setCourses(list);
    if (list.length > 0) {
      setSelectedCourseId(list[0].id);
      setSelectedCategoryId(list[0].categories?.[0]?.id || 0);
      if (!silentToast) onShowToastRef.current('success', 'Đã kết nối LMS / Moodle thành công', `Tìm thấy ${list.length} khóa học có quyền thêm câu hỏi.`);
    } else {
      setSelectedCourseId(0);
      setSelectedCategoryId(0);
      onShowToastRef.current('warning', 'Không tìm thấy khóa học', 'Tài khoản Moodle này chưa được gán quyền giảng viên ở khóa học nào.');
    }
  }, []);

  const loadCoursesFromSavedConnection = useCallback(async (savedUrl: string, signal?: AbortSignal) => {
    setLoadingCourses(true);
    setPushResult(null);
    try {
      const res = await apiClient.fetch(`${API_BASE}/exams/moodle/courses`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ useSavedConnection: true }), signal,
      });
      if (signal?.aborted) return;
      const data = await res.json().catch(() => ({}));
      if (res.status === 401 || res.status === 404) {
        setLinkedSession(null); setIsSwitching(false); setCourses([]); setSelectedCourseId(0); setSelectedCategoryId(0); setMoodleUrl(savedUrl);
        if (res.status === 401) {
          onShowToastRef.current('warning', 'Phiên liên kết Moodle hết hạn', 'Phiên liên kết LMS / Moodle đã hết hạn hoặc bị thu hồi. Vui lòng đăng nhập lại hoặc dán Token mới.');
        }
        return;
      }
      if (!res.ok) throw new Error(typeof data?.detail === 'string' ? data.detail : `Không thể tải khóa học Moodle (HTTP ${res.status}).`);
      const nextSession = toLinkedSession(data?.connection, savedUrl);
      if (nextSession) setLinkedSession(nextSession);
      applyCourses(Array.isArray(data?.courses) ? data.courses : [], true);
    } catch (err: any) {
      if (err?.name !== 'AbortError') onShowToastRef.current('error', 'Không thể tải danh sách môn', err?.message || 'Vui lòng kiểm tra kết nối Moodle và thử lại.');
    } finally {
      if (!signal?.aborted) setLoadingCourses(false);
    }
  }, [applyCourses]);

  const fetchCoursesWithToken = useCallback(async (
    targetUrl: string, targetToken: string, silentToast = false, instName?: string, instListOverride?: LinkedMoodleInstitution[],
  ) => {
    const cleanUrl = targetUrl.trim();
    const cleanToken = targetToken.trim();
    if (!cleanUrl || !cleanToken) {
      onShowToastRef.current('warning', 'Thiếu thông tin kết nối', 'Vui lòng nhập đầy đủ Moodle URL và Web Service Token.');
      return;
    }
    setLoadingCourses(true); setPushResult(null);
    try {
      const res = await apiClient.fetch(`${API_BASE}/exams/moodle/courses`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ moodleUrl: cleanUrl, wsToken: cleanToken, institutionName: instName }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(typeof data?.detail === 'string' ? data.detail : `Không thể kết nối Moodle (HTTP ${res.status}).`);
      const resolvedUrl = String(data?.moodleUrl || cleanUrl);
      saveMoodleUrlHint(resolvedUrl); clearLegacyMoodleSession();
      setMoodleUrl(resolvedUrl); setWsToken(''); setIsSwitching(false);
      setSelectedInstKey(findInstitutionKeyByUrl(instListOverride || institutions, resolvedUrl));
      setLinkedSession(toLinkedSession(data?.connection, resolvedUrl));
      applyCourses(Array.isArray(data?.courses) ? data.courses : [], silentToast);
    } catch (err: any) {
      onShowToastRef.current('error', 'Kết nối LMS / Moodle thất bại', err?.message || 'Vui lòng kiểm tra lại URL, Token và plugin local_quizgen_bridge.');
    } finally { setLoadingCourses(false); }
  }, [applyCourses, institutions]);

  // Runs strictly once per modal open — NEVER re-runs on dropdown/URL edits.
  useEffect(() => {
    if (!isOpen) return;
    setPushResult(null);
    setIsSwitching(false);
    const controller = new AbortController();
    let active = true;

    (async () => {
      const [connResult, instResult] = await Promise.allSettled([
        apiClient.fetch(`${API_BASE}/exams/moodle/connection`, { signal: controller.signal }).then((r) => (r.ok ? r.json().catch(() => null) : null)),
        fetch(`${API_BASE}/auth/moodle-institutions`, { signal: controller.signal }).then((r) => (r.ok ? r.json().catch(() => null) : null)),
      ]);
      if (!active) return;

      const instList: LinkedMoodleInstitution[] =
        instResult.status === 'fulfilled' && Array.isArray(instResult.value?.institutions)
          ? instResult.value.institutions
          : [];
      setInstitutions(instList);

      const connData = connResult.status === 'fulfilled' ? connResult.value : null;
      if (connData?.connected && connData?.moodleUrl) {
        const savedUrl = String(connData.moodleUrl);
        setLinkedSession(toLinkedSession(connData, savedUrl)); setMoodleUrl(savedUrl);
        setSelectedInstKey(findInstitutionKeyByUrl(instList, savedUrl));
        saveMoodleUrlHint(savedUrl); clearLegacyMoodleSession();
        await loadCoursesFromSavedConnection(savedUrl, controller.signal);
        return;
      }

      const legacySess = readLegacyMoodleSession();
      if (legacySess?.wsToken) {
        setMoodleUrl(legacySess.moodleUrl);
        setSelectedInstKey(findInstitutionKeyByUrl(instList, legacySess.moodleUrl));
        await fetchCoursesWithToken(legacySess.moodleUrl, legacySess.wsToken, true, legacySess.institutionName, instList);
        return;
      }

      setLinkedSession(null); setCourses([]); setSelectedCourseId(0); setSelectedCategoryId(0);
      const initUrl = readSavedUrlHint() || instList[0]?.moodleUrl || resolveDefaultMoodleUrl();
      setMoodleUrl(initUrl); setSelectedInstKey(findInstitutionKeyByUrl(instList, initUrl));
    })();

    return () => { active = false; controller.abort(); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOpen]);

  const activeCourse = useMemo(() => courses.find((c) => c.id === selectedCourseId) || null, [courses, selectedCourseId]);

  const handleSelectInstitution = (key: string) => {
    setSelectedInstKey(key);
    if (key === '__custom__') { setMoodleUrl(''); return; }
    const found = institutions.find((i) => getInstitutionKey(i) === key);
    if (found) setMoodleUrl(found.moodleUrl);
  };
  const handleMoodleUrlChange = (nextUrl: string) => {
    setMoodleUrl(nextUrl);
    setSelectedInstKey(findInstitutionKeyByUrl(institutions, nextUrl));
  };
  const handleSwitchAccount = () => {
    setIsSwitching(true); setCourses([]); setSelectedCourseId(0); setSelectedCategoryId(0);
    setWsToken(''); setPassword(''); setPushResult(null);
    setSelectedInstKey(findInstitutionKeyByUrl(institutions, moodleUrl));
  };
  const handleCancelSwitch = () => {
    if (!linkedSession) return;
    setIsSwitching(false); setMoodleUrl(linkedSession.moodleUrl);
    setSelectedInstKey(findInstitutionKeyByUrl(institutions, linkedSession.moodleUrl));
    void loadCoursesFromSavedConnection(linkedSession.moodleUrl);
  };

  const handleConnectCredentials = async () => {
    const cleanUrl = moodleUrl.trim();
    const cleanUser = username.trim();
    if (!cleanUrl || !cleanUser || !password) {
      onShowToastRef.current('warning', 'Thiếu thông tin kết nối', 'Vui lòng nhập đầy đủ Moodle URL, tên đăng nhập và mật khẩu.');
      return;
    }
    setLoadingCourses(true); setPushResult(null);
    try {
      const res = await apiClient.fetch(`${API_BASE}/exams/moodle/connect-credentials`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ moodleUrl: cleanUrl, username: cleanUser, password, institutionName: selectedInstitutionName }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(typeof data?.detail === 'string' ? data.detail : `Không thể đăng nhập Moodle (HTTP ${res.status}).`);
      const nextUrl = String(data?.moodleUrl || cleanUrl);
      setMoodleUrl(nextUrl); setPassword(''); setWsToken(''); setIsSwitching(false);
      setSelectedInstKey(findInstitutionKeyByUrl(institutions, nextUrl));
      saveMoodleUrlHint(nextUrl); clearLegacyMoodleSession();
      setLinkedSession(toLinkedSession(data?.connection, nextUrl));
      applyCourses(Array.isArray(data?.courses) ? data.courses : []);
    } catch (err: any) {
      onShowToastRef.current('error', 'Đăng nhập LMS / Moodle thất bại', err?.message || 'Vui lòng kiểm tra lại tài khoản và URL.');
    } finally { setLoadingCourses(false); }
  };

  const handleUnlink = async () => {
    setUnlinking(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/exams/moodle/connection`, { method: 'DELETE' });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(typeof data?.detail === 'string' ? data.detail : `Không thể hủy liên kết (HTTP ${res.status}).`);
      }
      clearLegacyMoodleSession();
      setLinkedSession(null); setIsSwitching(false); setCourses([]); setSelectedCourseId(0); setSelectedCategoryId(0); setWsToken(''); setPushResult(null);
      onShowToastRef.current('success', 'Đã hủy liên kết LMS / Moodle', 'Đã hủy liên kết tài khoản Moodle và xóa token lưu trữ bảo mật.');
    } catch (err: any) {
      onShowToastRef.current('error', 'Hủy liên kết thất bại', err?.message || 'Vui lòng thử lại sau.');
    } finally { setUnlinking(false); }
  };

  const handlePushToMoodle = async () => {
    if (!selectedCourseId) return onShowToastRef.current('warning', 'Chưa chọn khóa học', 'Vui lòng tải và chọn khóa học đích trên Moodle trước.');
    if (questions.length === 0) return onShowToastRef.current('warning', 'Chưa có câu hỏi', 'Không có câu hỏi nào để đẩy sang Moodle.');
    setPushing(true); setPushResult(null);
    try {
      const baseTitle = examTitle || subjectName || 'De_Thi_QuizGen_AI';
      const common = { courseId: selectedCourseId, categoryId: selectedCategoryId, title: baseTitle, categoryName: examTitle || subjectName || 'QuizGen_AI', questions, includeExplanation, trueFalseMode, examStandard };
      const payload = linkedSession && !isSwitching ? { useSavedConnection: true, ...common } : { moodleUrl: moodleUrl.trim(), wsToken: wsToken.trim(), ...common };
      const res = await apiClient.fetch(`${API_BASE}/exams/moodle/push`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(typeof data?.detail === 'string' ? data.detail : `Đẩy đề thất bại (HTTP ${res.status}).`);
      const importedCount = typeof data?.importedCount === 'number' ? data.importedCount : questions.length;
      setPushResult({ importedCount, courseId: Number(data?.courseId || selectedCourseId), categoryId: Number(data?.categoryId || selectedCategoryId || 0) });
      onShowToastRef.current('success', 'Đã đẩy đề lên LMS / Moodle', `Đã nạp thành công ${importedCount} câu hỏi vào Ngân hàng câu hỏi khóa học.`);
    } catch (err: any) {
      onShowToastRef.current('error', 'Đẩy đề sang LMS / Moodle thất bại', err?.message || 'Không thể đồng bộ sang Moodle Question Bank.');
    } finally { setPushing(false); }
  };

  return (
    <AccessibleModal isOpen={isOpen} onClose={onClose} dataTestId="qbank-moodle-push-modal" zIndexClass="z-[140]" title="Đẩy Đề Thi Trực Tiếp Sang LMS / Moodle" panelClassName="bg-white rounded-3xl border border-slate-200 shadow-2xl max-w-xl w-full overflow-hidden flex flex-col max-h-[92dvh]">
      <div className="px-4 sm:px-5 py-3.5 border-b border-slate-100 bg-slate-50 flex items-center justify-between gap-3">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="w-8 h-8 rounded-xl bg-indigo-50 text-indigo-600 flex items-center justify-center shrink-0"><UploadCloud className="w-4 h-4" /></div>
          <div className="min-w-0">
            <h3 className="text-sm font-extrabold text-slate-900 truncate">Đẩy Đề Sang LMS / Moodle</h3>
            <p className="text-[11px] text-slate-500 truncate">Kết nối qua <span className="font-semibold text-indigo-700">local_quizgen_bridge</span> • {questions.length} câu sẵn sàng</p>
          </div>
        </div>
        <button type="button" data-testid="qbank-moodle-push-close-btn" onClick={onClose} className="w-8 h-8 rounded-lg border border-slate-200 bg-white hover:bg-rose-50 text-slate-500 hover:text-rose-600 inline-flex items-center justify-center cursor-pointer shrink-0" title="Đóng"><X className="w-4 h-4" /></button>
      </div>
      <div className="p-4 sm:p-5 overflow-y-auto space-y-4 text-xs">
        <MoodleConnectionForm
          linkedSession={linkedSession}
          isSwitching={isSwitching}
          onSwitchAccount={handleSwitchAccount}
          onCancelSwitch={handleCancelSwitch}
          onUnlink={() => void handleUnlink()}
          unlinking={unlinking}
          institutions={institutions} selectedInstKey={selectedInstKey} onSelectInstitution={handleSelectInstitution}
          authMode={authMode} onAuthModeChange={setAuthMode} moodleUrl={moodleUrl} onMoodleUrlChange={handleMoodleUrlChange}
          username={username} onUsernameChange={setUsername} password={password} onPasswordChange={setPassword}
          wsToken={wsToken} onWsTokenChange={setWsToken} loadingCourses={loadingCourses}
          onConnectCredentials={() => void handleConnectCredentials()}
          onFetchCoursesByToken={() => void fetchCoursesWithToken(moodleUrl, wsToken, false, selectedInstitutionName)}
        />
        <div className="p-3.5 rounded-2xl bg-slate-50 border border-slate-200 space-y-3">
          <div className="font-bold text-slate-800">Bước 2: Chọn khóa học &amp; tùy chọn nạp câu hỏi</div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            <div>
              <label className="block text-[11px] font-bold text-slate-700 mb-1">Khóa học đích trên Moodle</label>
              <select data-testid="qbank-moodle-course-select" value={selectedCourseId} onChange={(e) => { const cid = Number(e.target.value); setSelectedCourseId(cid); setSelectedCategoryId(courses.find((c) => c.id === cid)?.categories?.[0]?.id || 0); }} disabled={courses.length === 0} className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs text-slate-800 outline-none focus:border-[#008689] disabled:bg-slate-100">
                {courses.length === 0 ? <option value={0}>-- Kết nối ở Bước 1 để tải môn --</option> : courses.map((c) => <option key={c.id} value={c.id}>{c.shortname ? `[${c.shortname}] ` : ''}{c.fullname}</option>)}
              </select>
            </div>
            <div>
              <label className="block text-[11px] font-bold text-slate-700 mb-1">Thư mục Question Category</label>
              <select data-testid="qbank-moodle-category-select" value={selectedCategoryId} onChange={(e) => setSelectedCategoryId(Number(e.target.value))} disabled={!activeCourse || activeCourse.categories.length === 0} className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs text-slate-800 outline-none focus:border-[#008689] disabled:bg-slate-100">
                {!activeCourse || activeCourse.categories.length === 0 ? <option value={0}>Thư mục mặc định của khóa học</option> : (
                  <>
                    {activeCourse.categories.map((cat) => <option key={cat.id} value={cat.id}>{cat.name}</option>)}
                    <option value={0}>+ Tạo thư mục mới theo tên đề thi</option>
                  </>
                )}
              </select>
            </div>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 items-center pt-1">
            <div>
              <label className="block text-[11px] font-bold text-slate-700 mb-1">Xử lý câu Đúng / Sai nhóm</label>
              <select data-testid="qbank-moodle-tf-mode-select" value={trueFalseMode} onChange={(e) => setTrueFalseMode(e.target.value === 'split' ? 'split' : 'cloze')} className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs text-slate-800 outline-none focus:border-[#008689]">
                <option value="cloze">Gộp Cloze (1 câu đủ 4 ý)</option>
                <option value="split">Tách từng câu True/False riêng</option>
              </select>
            </div>
            <label className="flex items-center gap-2 cursor-pointer pt-4 sm:pt-5">
              <input type="checkbox" data-testid="qbank-moodle-explanation-checkbox" checked={includeExplanation} onChange={(e) => setIncludeExplanation(e.target.checked)} className="w-4 h-4 accent-[#008689] cursor-pointer" />
              <span className="font-semibold text-slate-700">Đẩy kèm lời giải chi tiết</span>
            </label>
          </div>
        </div>
        {pushResult && (
          <div className="p-3.5 rounded-2xl bg-emerald-50 border border-emerald-200 flex items-start gap-2.5 text-emerald-900">
            <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
            <div>
              <div className="font-extrabold">Đồng bộ thành công {pushResult.importedCount} câu hỏi!</div>
              <div className="text-[11px] text-emerald-800 mt-0.5">Khóa học ID #{pushResult.courseId} • Category ID #{pushResult.categoryId}. Bạn có thể mở Question Bank trên Moodle để kiểm tra ngay.</div>
            </div>
          </div>
        )}
      </div>
      <div className="px-4 sm:px-5 py-3.5 border-t border-slate-100 bg-slate-50/70 flex flex-col-reverse sm:flex-row items-stretch sm:items-center justify-end gap-2">
        <button type="button" data-testid="qbank-moodle-push-cancel-btn" onClick={onClose} className="px-3.5 py-2 rounded-xl bg-white hover:bg-slate-50 border border-slate-200 text-slate-700 text-xs font-semibold cursor-pointer text-center">Đóng</button>
        <button type="button" data-testid="qbank-moodle-push-submit-btn" disabled={pushing || !selectedCourseId || questions.length === 0} onClick={() => void handlePushToMoodle()} className="px-4 py-2 rounded-xl bg-[#008689] hover:bg-[#007073] text-white text-xs font-bold inline-flex items-center justify-center gap-1.5 shadow-sm disabled:opacity-50 cursor-pointer">
          {pushing ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <UploadCloud className="w-3.5 h-3.5" />}
          <span>{pushing ? 'Đang đẩy đề sang Moodle...' : `Đẩy ${questions.length} câu sang Moodle`}</span>
        </button>
      </div>
    </AccessibleModal>
  );
};
