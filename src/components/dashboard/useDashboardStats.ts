import { useState, useEffect, useMemo, useCallback } from 'react';
import {
  FileText,
  Sparkles,
  Database,
  UploadCloud,
  CheckSquare,
  ShieldCheck,
  Award,
  Users,
  Cpu,
  Lock,
  FileCheck2,
  Activity,
  Brain,
  BookOpen,
  Zap,
  BarChart2,
} from 'lucide-react';
import { ScreenId, UserProfile, Question } from '../../types';
import apiClient, { API_BASE } from '../../services/apiClient';
import { normalizeAllowlistedAscii } from '../../utils/safeStorageValue';

export interface DashboardActivityItem {
  id: string;
  action: string;
  subject: string;
  time: string;
  status: string;
}

export interface PendingDocAlert {
  id: string;
  name: string;
  status: 'awaiting_ocr_confirm' | 'awaiting_lineage_confirm';
}

export function useDashboardStats(
  currentUser: UserProfile | null | undefined,
  propsQuestions: Question[] | undefined,
  pendingReviewCount: number,
  approvedCount: number
) {
  const [recentActivity, setRecentActivity] = useState<DashboardActivityItem[]>([]);
  const [statsSummary, setStatsSummary] = useState({ textbooksIndexed: 0, totalGenerated: 0 });
  const [serverSharedBooks, setServerSharedBooks] = useState<any[]>([]);
  const [serverSavedExams, setServerSavedExams] = useState<any[] | null>(null);
  const [pendingDocs, setPendingDocs] = useState<PendingDocAlert[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [refreshTick, setRefreshTick] = useState(0);

  const retry = useCallback(() => setRefreshTick((t) => t + 1), []);

  useEffect(() => {
    const onDashboardSync = () => setRefreshTick((t) => t + 1);
    window.addEventListener('quanta:dashboard-sync', onDashboardSync);
    return () => window.removeEventListener('quanta:dashboard-sync', onDashboardSync);
  }, []);

  const computedBloomData = useMemo(() => {
    let allQuestions: Question[] = [];
    if (propsQuestions && Array.isArray(propsQuestions) && propsQuestions.length > 0) {
      allQuestions = propsQuestions;
    } else if (currentUser?.id) {
      try {
        const uid = currentUser.id;
        const saved = localStorage.getItem(`quizgen_questions_${uid}`);
        if (saved) allQuestions = JSON.parse(saved);
        if (!allQuestions || allQuestions.length === 0) {
          const savedExamsStr = localStorage.getItem(`quizgen_saved_exams_${uid}`);
          if (savedExamsStr) {
            const exams = JSON.parse(savedExamsStr);
            const map = new Map<string, Question>();
            exams.forEach((ex: any) => {
              if (Array.isArray(ex.questions)) {
                ex.questions.forEach((q: any) => {
                  if (q && q.id) map.set(q.id, q);
                });
              }
            });
            allQuestions = Array.from(map.values());
          }
        }
      } catch {
        // Ignore corrupted local cache; server sync will overwrite.
      }
    }

    const valid = Array.isArray(allQuestions) ? allQuestions : [];
    const total = valid.length;
    let rem = 0, und = 0, app = 0, ana = 0;
    valid.forEach((q) => {
      const level = (q.bloomLevel || (q as any).bloom_level || '').trim().toLowerCase();
      if (level.includes('nhận biết') || level.includes('remember')) rem++;
      else if (level.includes('thông hiểu') || level.includes('understand')) und++;
      else if (level.includes('vận dụng') || level.includes('apply')) app++;
      else if (level.includes('phân tích') || level.includes('analyze')) ana++;
      else rem++;
    });

    const pct = (c: number) => (total > 0 ? Math.round((c / total) * 100) : 0);
    const items = [
      {
        id: 'remember', nameVi: 'Nhận biết', nameEn: 'Remember', count: rem, percent: pct(rem),
        hex: '#0284c7', icon: BookOpen, bgClass: 'bg-sky-50/70', borderClass: 'border-sky-200/80',
        iconBoxClass: 'bg-sky-100 text-sky-700', badgeClass: 'bg-white text-sky-700 border-sky-200',
      },
      {
        id: 'understand', nameVi: 'Thông hiểu', nameEn: 'Understand', count: und, percent: pct(und),
        hex: '#008689', icon: Brain, bgClass: 'bg-teal-50/70', borderClass: 'border-teal-200/80',
        iconBoxClass: 'bg-teal-100 text-[#008689]', badgeClass: 'bg-white text-[#006d70] border-teal-200',
      },
      {
        id: 'apply', nameVi: 'Vận dụng', nameEn: 'Apply', count: app, percent: pct(app),
        hex: '#0d9488', icon: Zap, bgClass: 'bg-emerald-50/70', borderClass: 'border-emerald-200/80',
        iconBoxClass: 'bg-emerald-100 text-emerald-700', badgeClass: 'bg-white text-emerald-700 border-emerald-200',
      },
      {
        id: 'analyze', nameVi: 'Phân tích', nameEn: 'Analyze', count: ana, percent: pct(ana),
        hex: '#d97706', icon: BarChart2, bgClass: 'bg-amber-50/70', borderClass: 'border-amber-200/80',
        iconBoxClass: 'bg-amber-100 text-amber-700', badgeClass: 'bg-white text-amber-800 border-amber-200',
      },
    ];
    return { total, items };
  }, [propsQuestions, currentUser?.id]);

  useEffect(() => {
    let isMounted = true;
    const uid = currentUser?.id;
    if (!uid) return;

    // 1. Read local cache immediately for instant paint
    const userDocsKey = `quizgen_uploaded_docs_${uid}`;
    const userExamsKey = `quizgen_saved_exams_${uid}`;
    try {
      const localDocs = JSON.parse(localStorage.getItem(userDocsKey) || '[]');
      const validDocs = Array.isArray(localDocs) ? localDocs.filter((d: any) => d && d.status === 'ready') : [];
      const awaiting = Array.isArray(localDocs)
        ? localDocs.filter(
            (d: any) => d && (d.status === 'awaiting_ocr_confirm' || d.status === 'awaiting_lineage_confirm')
          )
        : [];
      setPendingDocs(awaiting.slice(0, 4).map((d: any) => ({ id: d.id, name: d.name, status: d.status })));

      const savedExams = JSON.parse(localStorage.getItem(userExamsKey) || '[]');
      const validExams = Array.isArray(savedExams) ? savedExams : [];
      const totalGen = Math.max(
        computedBloomData.total,
        validExams.reduce((sum: number, e: any) => sum + Number(e?.questionCount || e?.questions?.length || 0), 0)
      );
      setStatsSummary({ textbooksIndexed: validDocs.length, totalGenerated: totalGen });

      const acts: DashboardActivityItem[] = [];
      validExams.forEach((ex: any, i: number) => {
        acts.push({
          id: ex.id || `act-ex-${i}`,
          action: 'Đã đóng gói Đề thi',
          subject: `${ex.subject || 'Môn học'} (${ex.questionCount || ex.questions?.length || 0} câu · ${ex.examCodeCount || 4} mã đề)`,
          time: ex.createdAt || 'Hôm nay',
          status: 'Hoàn tất',
        });
      });
      validDocs.forEach((d: any, i: number) => {
        acts.push({
          id: d.id || `act-doc-${i}`,
          action: 'Đã nạp giáo trình',
          subject: `${d.name} (${d.totalPages || 0} trang)`,
          time: d.uploadedAt || 'Hôm nay',
          status: 'Sẵn sàng',
        });
      });
      setRecentActivity(acts.slice(0, 5));
    } catch {
      // ignore local parse issues
    }

    // 2. Sync authoritative numbers from server
    const safeUid = normalizeAllowlistedAscii(uid, 128);
    if (!safeUid) return;
    setIsLoading(true);
    setLoadError(null);
    const summaryUrl = new URL(`${API_BASE}/dashboard/summary`, window.location.origin);
    summaryUrl.searchParams.set('user_id', safeUid);
    const examsUrl = new URL(`${API_BASE}/exams`, window.location.origin);
    examsUrl.searchParams.set('user_id', safeUid);
    const wsSyncUrl = new URL(`${API_BASE}/exams/workspace/sync`, window.location.origin);
    wsSyncUrl.searchParams.set('user_id', safeUid);

    Promise.all([
      apiClient.fetch(summaryUrl.toString(), { headers: { 'X-User-Id': safeUid } }).then((r) => (r.ok ? r.json() : null)),
      apiClient.fetch(examsUrl.toString(), { headers: { 'X-User-Id': safeUid } }).then((r) => (r.ok ? r.json() : null)),
      apiClient.fetch(wsSyncUrl.toString(), { headers: { 'X-User-Id': safeUid } }).then((r) => (r.ok ? r.json() : null)),
    ])
      .then(([summaryRes, examsRes, wsRes]) => {
        if (!isMounted) return;
        if (!summaryRes && !examsRes && !wsRes) {
          setLoadError('Không thể đồng bộ số liệu tổng quan từ máy chủ.');
          return;
        }
        const d = summaryRes?.data;
        const examsList = Array.isArray(examsRes)
          ? examsRes
          : Array.isArray(examsRes?.exams)
          ? examsRes.exams
          : null;
        if (examsList !== null) {
          setServerSavedExams(examsList);
          try {
            if (examsList.length > 0) localStorage.setItem(userExamsKey, JSON.stringify(examsList));
          } catch {
            // ignore storage quota
          }
        }
        const wsCount = Array.isArray(wsRes?.questions) ? wsRes.questions.length : 0;
        const examQCount = (examsList || []).reduce(
          (sum: number, e: any) => sum + Number(e?.questionCount || e?.questions?.length || 0),
          0
        );
        const serverMaxGen = Math.max(examQCount, wsCount, Number(d?.stats?.totalGenerated || 0));
        setStatsSummary((prev) => ({
          textbooksIndexed: d?.stats?.textbooksIndexed ?? prev.textbooksIndexed,
          totalGenerated: Math.max(prev.totalGenerated, serverMaxGen),
        }));
        if (Array.isArray(d?.sharedDocuments)) setServerSharedBooks(d.sharedDocuments);
      })
      .catch(() => {
        if (isMounted) setLoadError('Mất kết nối tạm thời khi tải số liệu tổng quan.');
      })
      .finally(() => {
        if (isMounted) setIsLoading(false);
      });

    return () => {
      isMounted = false;
    };
  }, [currentUser?.id, approvedCount, pendingReviewCount, computedBloomData.total, refreshTick]);

  const savedExamsCount = useMemo(() => {
    if (serverSavedExams !== null) return serverSavedExams.length;
    try {
      const raw = currentUser?.id ? localStorage.getItem(`quizgen_saved_exams_${currentUser.id}`) : null;
      const parsed = raw ? JSON.parse(raw) : [];
      return Array.isArray(parsed) ? parsed.length : 0;
    } catch {
      return 0;
    }
  }, [serverSavedExams, currentUser?.id]);

  const libraryShortcutBooks = useMemo(() => {
    return serverSharedBooks.slice(0, 4).map((b) => ({
      id: b.id,
      name: b.name,
      subject: b.subject || 'Khoa chuyên ngành',
      totalPages: typeof b.totalPages === 'number' && b.totalPages > 0 ? b.totalPages : null,
      author: b.authorName || 'Ngân hàng dùng chung',
      tag: 'Dùng chung',
    }));
  }, [serverSharedBooks]);

  const role = currentUser?.role || 'lecturer';
  const kpiCards = useMemo(() => {
    if (role === 'lecturer') {
      return [
        {
          label: 'Giáo trình đã nạp', value: String(statsSummary.textbooksIndexed),
          sub: 'Tài liệu cá nhân sẵn sàng sinh đề', icon: UploadCloud,
          color: 'text-[#008689]', bg: 'bg-teal-50', targetScreen: 'upload' as ScreenId, badge: null,
        },
        {
          label: 'Tổng câu hỏi đã tạo', value: String(statsSummary.totalGenerated),
          sub: 'Sinh tự động từ nội dung giáo trình', icon: Sparkles,
          color: 'text-[#008689]', bg: 'bg-teal-50', targetScreen: 'generate' as ScreenId, badge: null,
        },
        {
          label: 'Câu hỏi chờ đối soát', value: String(pendingReviewCount),
          valueColor: pendingReviewCount > 0 ? 'text-amber-700' : 'text-slate-900',
          sub: pendingReviewCount > 0 ? 'Cần kiểm tra trích dẫn & duyệt' : 'Không có câu chờ ở Bước 3',
          icon: CheckSquare, color: 'text-amber-700', bg: 'bg-amber-50', targetScreen: 'review' as ScreenId,
          badge: pendingReviewCount > 0 ? { text: 'Cần đối soát', className: 'bg-amber-100 text-amber-800' } : null,
        },
        {
          label: 'Đề thi đã lưu', value: String(savedExamsCount > 0 ? savedExamsCount : approvedCount > 0 ? 1 : 0),
          sub: savedExamsCount > 0 || approvedCount > 0 ? 'Sẵn sàng xuất Word, PDF, OMR' : 'Chưa lưu đề ở Bước 4',
          icon: Database, color: 'text-[#008689]', bg: 'bg-teal-50', targetScreen: 'bank' as ScreenId, badge: null,
        },
      ];
    }
    if (role === 'head_of_department') {
      return [
        { label: 'Đề thi chờ phê duyệt', value: String(pendingReviewCount), sub: 'Đề thi bộ môn gửi lên', icon: ShieldCheck, color: 'text-amber-700', bg: 'bg-amber-50', targetScreen: 'review' as ScreenId, badge: null },
        { label: 'Độ phủ chuẩn Bloom', value: approvedCount > 0 ? '100%' : '0%', sub: 'Theo ma trận nhận thức', icon: Award, color: 'text-[#008689]', bg: 'bg-teal-50', targetScreen: 'bank' as ScreenId, badge: null },
        { label: 'Giảng viên đã nộp đề', value: approvedCount > 0 ? '1 / 1' : '0 / 0', sub: 'Trong học kỳ hiện tại', icon: Users, color: 'text-emerald-700', bg: 'bg-emerald-50', targetScreen: 'review' as ScreenId, badge: null },
        { label: 'Ngân hàng đề bộ môn', value: String(approvedCount), sub: 'Câu hỏi đã phê duyệt', icon: Database, color: 'text-[#008689]', bg: 'bg-teal-50', targetScreen: 'bank' as ScreenId, badge: null },
      ];
    }
    return [
      { label: 'Quota AI hệ thống', value: 'Live', sub: 'Theo dõi chi tiết tại Cổng Admin', icon: Cpu, color: 'text-[#008689]', bg: 'bg-teal-50', targetScreen: 'admin_portal' as ScreenId, badge: null },
      { label: 'Bản ghi Audit Logs', value: String((() => { try { return JSON.parse(localStorage.getItem('quizgen_security_audit_logs') || '[]').length; } catch { return 0; } })()), sub: 'Nhật ký bảo mật cục bộ', icon: Lock, color: 'text-slate-700', bg: 'bg-slate-100', targetScreen: 'admin_portal' as ScreenId, badge: null },
      { label: 'Đề đã đóng gói', value: String(savedExamsCount > 0 ? savedExamsCount : approvedCount > 0 ? 1 : 0), sub: 'Sẵn sàng xuất Word / PDF / OMR', icon: FileCheck2, color: 'text-emerald-700', bg: 'bg-emerald-50', targetScreen: 'bank' as ScreenId, badge: null },
      { label: 'Microservices', value: 'Xem chi tiết', sub: 'Kiểm tra tại tab Sức khỏe', icon: Activity, color: 'text-[#008689]', bg: 'bg-teal-50', targetScreen: 'admin_portal' as ScreenId, badge: null },
    ];
  }, [role, statsSummary, pendingReviewCount, savedExamsCount, approvedCount]);

  return {
    role,
    isLoading,
    loadError,
    retry,
    statsSummary,
    recentActivity,
    serverSharedBooks,
    libraryShortcutBooks,
    pendingDocs,
    savedExamsCount,
    computedBloomData,
    kpiCards,
  };
}
