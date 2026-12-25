import React, { useState, useEffect, useMemo } from 'react';
import {
  FileText,
  Sparkles,
  Database,
  ArrowRight,
  Clock,
  BookOpen,
  ShieldCheck,
  Activity,
  Award,
  Users,
  Lock,
  Cpu,
  FileCheck2,
  UploadCloud,
  CheckSquare,
  Check,
  Calendar,
  BarChart2,
  PieChart,
  Lightbulb,
  Brain,
  GraduationCap,
  GitBranch,
} from 'lucide-react';
import { ScreenId, UserProfile, Question } from '../types';
import apiClient, { API_BASE } from '../services/apiClient';
import { normalizeAllowlistedAscii } from '../utils/safeStorageValue';
import { useTheme } from '../context/ThemeContext';
import { ThemeKpiFlowerCorner } from './ThemeFestiveComponents';

interface DashboardScreenProps {
  onNavigate: (screen: ScreenId) => void;
  pendingReviewCount: number;
  approvedCount: number;
  currentUser?: UserProfile | null;
  questions?: Question[];
}

export const DashboardScreen: React.FC<DashboardScreenProps> = ({
  onNavigate,
  pendingReviewCount,
  approvedCount,
  currentUser,
  questions: propsQuestions,
}) => {
  const { currentTheme, activeThemeId } = useTheme();
  const role = currentUser?.role || 'lecturer';
  const [recentActivity, setRecentActivity] = useState<any[]>([]);

  const [bloomDistribution, setBloomDistribution] = useState([
    { level: 'Nhận biết (Remember)', percent: 0, count: 0, color: 'bg-sky-500' },
    { level: 'Thông hiểu (Understand)', percent: 0, count: 0, color: 'bg-[#008689]' },
    { level: 'Vận dụng (Apply)', percent: 0, count: 0, color: 'bg-teal-600' },
    { level: 'Phân tích (Analyze)', percent: 0, count: 0, color: 'bg-amber-500' }
  ]);

  const [statsSummary, setStatsSummary] = useState({
    textbooksIndexed: 0,
    totalGenerated: 0
  });

  const [serverSharedBooks, setServerSharedBooks] = useState<any[]>([]);
  const [serverSavedExams, setServerSavedExams] = useState<any[] | null>(null);
  const [dashboardRefreshTick, setDashboardRefreshTick] = useState(0);

  useEffect(() => {
    const onDashboardSync = () => {
      setDashboardRefreshTick((t) => t + 1);
    };
    window.addEventListener('quanta:dashboard-sync', onDashboardSync);
    return () => window.removeEventListener('quanta:dashboard-sync', onDashboardSync);
  }, []);

  // Hover state for interactive donut chart & cards
  const [hoveredLevel, setHoveredLevel] = useState<string | null>(null);

  // Compute unified Bloom Taxonomy metrics from actual questions
  const computedBloomData = useMemo(() => {
    let allQuestions: Question[] = [];
    if (propsQuestions && Array.isArray(propsQuestions) && propsQuestions.length > 0) {
      allQuestions = propsQuestions;
    } else if (currentUser?.id) {
      try {
        const uid = currentUser.id;
        const saved = localStorage.getItem(`quizgen_questions_${uid}`);
        if (saved) {
          allQuestions = JSON.parse(saved);
        }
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
        if (!allQuestions || allQuestions.length === 0) {
          const savedHistStr = localStorage.getItem(`quizgen_generation_history_${uid}`);
          if (savedHistStr) {
            const hist = JSON.parse(savedHistStr);
            const map = new Map<string, Question>();
            hist.forEach((h: any) => {
              if (Array.isArray(h.questions)) {
                h.questions.forEach((q: any) => {
                  if (q && q.id) map.set(q.id, q);
                });
              }
            });
            allQuestions = Array.from(map.values());
          }
        }
      } catch {}
    }

    const validQuestions = Array.isArray(allQuestions) ? allQuestions : [];
    const total = validQuestions.length;

    let rememberCount = 0;
    let understandCount = 0;
    let applyCount = 0;
    let analyzeCount = 0;

    validQuestions.forEach((q) => {
      const level = (q.bloomLevel || (q as any).bloom_level || '').trim().toLowerCase();
      if (level.includes('nhận biết') || level.includes('remember')) {
        rememberCount++;
      } else if (level.includes('thông hiểu') || level.includes('understand')) {
        understandCount++;
      } else if (level.includes('vận dụng') || level.includes('apply')) {
        applyCount++;
      } else if (level.includes('phân tích') || level.includes('analyze')) {
        analyzeCount++;
      } else {
        rememberCount++;
      }
    });

    // If no questions in storage/props, check if API provided distribution
    if (total === 0 && Array.isArray(bloomDistribution) && bloomDistribution.some((b) => b.count > 0)) {
      const apiTotal = bloomDistribution.reduce((acc, b) => acc + (b.count || 0), 0);
      if (apiTotal > 0) {
        return {
          total: apiTotal,
          items: [
            {
              id: 'remember',
              nameVi: 'Nhận biết',
              nameEn: 'Remember',
              count: bloomDistribution[0]?.count || 0,
              percent: Math.round(((bloomDistribution[0]?.count || 0) / apiTotal) * 100),
              hex: '#8B5CF6',
              bgClass: 'bg-[#FAF5FF]',
              borderClass: 'border-purple-200/80',
              badgeClass: 'bg-purple-100 text-purple-700 border-purple-200',
              iconBoxClass: 'bg-purple-100 text-purple-600',
              textClass: 'text-purple-700',
              icon: BookOpen,
            },
            {
              id: 'understand',
              nameVi: 'Thông hiểu',
              nameEn: 'Understand',
              count: bloomDistribution[1]?.count || 0,
              percent: Math.round(((bloomDistribution[1]?.count || 0) / apiTotal) * 100),
              hex: '#3B82F6',
              bgClass: 'bg-[#EFF6FF]',
              borderClass: 'border-blue-200/80',
              badgeClass: 'bg-blue-100 text-blue-700 border-blue-200',
              iconBoxClass: 'bg-blue-100 text-blue-600',
              textClass: 'text-blue-700',
              icon: Lightbulb,
            },
            {
              id: 'apply',
              nameVi: 'Vận dụng',
              nameEn: 'Apply',
              count: bloomDistribution[2]?.count || 0,
              percent: Math.round(((bloomDistribution[2]?.count || 0) / apiTotal) * 100),
              hex: '#06B6D4',
              bgClass: 'bg-[#ECFEFF]',
              borderClass: 'border-cyan-200/80',
              badgeClass: 'bg-cyan-100 text-cyan-700 border-cyan-200',
              iconBoxClass: 'bg-cyan-100 text-cyan-700',
              textClass: 'text-cyan-700',
              icon: Cpu,
            },
            {
              id: 'analyze',
              nameVi: 'Phân tích',
              nameEn: 'Analyze',
              count: bloomDistribution[3]?.count || 0,
              percent: Math.round(((bloomDistribution[3]?.count || 0) / apiTotal) * 100),
              hex: '#F59E0B',
              bgClass: 'bg-[#FFFBEB]',
              borderClass: 'border-amber-200/80',
              badgeClass: 'bg-amber-100 text-amber-700 border-amber-200',
              iconBoxClass: 'bg-amber-100 text-amber-600',
              textClass: 'text-amber-700',
              icon: GitBranch,
            },
          ],
        };
      }
    }

    const calcPercent = (cnt: number) => (total > 0 ? Math.round((cnt / total) * 100) : 0);

    return {
      total,
      items: [
        {
          id: 'remember',
          nameVi: 'Nhận biết',
          nameEn: 'Remember',
          count: rememberCount,
          percent: calcPercent(rememberCount),
          hex: '#8B5CF6',
          bgClass: 'bg-[#FAF5FF]',
          borderClass: 'border-purple-200/80',
          badgeClass: 'bg-purple-100 text-purple-700 border-purple-200',
          iconBoxClass: 'bg-purple-100 text-purple-600',
          textClass: 'text-purple-700',
          icon: BookOpen,
        },
        {
          id: 'understand',
          nameVi: 'Thông hiểu',
          nameEn: 'Understand',
          count: understandCount,
          percent: calcPercent(understandCount),
          hex: '#3B82F6',
          bgClass: 'bg-[#EFF6FF]',
          borderClass: 'border-blue-200/80',
          badgeClass: 'bg-blue-100 text-blue-700 border-blue-200',
          iconBoxClass: 'bg-blue-100 text-blue-600',
          textClass: 'text-blue-700',
          icon: Lightbulb,
        },
        {
          id: 'apply',
          nameVi: 'Vận dụng',
          nameEn: 'Apply',
          count: applyCount,
          percent: calcPercent(applyCount),
          hex: '#06B6D4',
          bgClass: 'bg-[#ECFEFF]',
          borderClass: 'border-cyan-200/80',
          badgeClass: 'bg-cyan-100 text-cyan-700 border-cyan-200',
          iconBoxClass: 'bg-cyan-100 text-cyan-700',
          textClass: 'text-cyan-700',
          icon: Cpu,
        },
        {
          id: 'analyze',
          nameVi: 'Phân tích',
          nameEn: 'Analyze',
          count: analyzeCount,
          percent: calcPercent(analyzeCount),
          hex: '#F59E0B',
          bgClass: 'bg-[#FFFBEB]',
          borderClass: 'border-amber-200/80',
          badgeClass: 'bg-amber-100 text-amber-700 border-amber-200',
          iconBoxClass: 'bg-amber-100 text-amber-600',
          textClass: 'text-amber-700',
          icon: GitBranch,
        },
      ],
    };
  }, [propsQuestions, bloomDistribution, currentUser?.id]);

  // Circumference for Donut Chart (radius = 65)
  const donutRadius = 65;
  const donutCircumference = 2 * Math.PI * donutRadius; // ~408.41

  const donutSlices = useMemo(() => {
    const total = computedBloomData.total;
    if (total === 0) return [];

    const nonZeroItems = computedBloomData.items.filter((item) => item.count > 0);
    const gap = nonZeroItems.length > 1 ? 3 : 0;

    let accumulatedOffset = 0;
    return computedBloomData.items.map((item) => {
      const fraction = total > 0 ? item.count / total : 0;
      const arcLength = fraction * donutCircumference;
      const dashLength = item.count > 0 ? Math.max(0, arcLength - gap) : 0;
      const dasharray = item.count > 0 ? `${dashLength} ${donutCircumference - dashLength}` : `0 ${donutCircumference}`;
      const offset = -accumulatedOffset;
      if (item.count > 0) {
        accumulatedOffset += arcLength;
      }
      return {
        ...item,
        fraction,
        arcLength,
        dasharray,
        offset,
      };
    });
  }, [computedBloomData, donutCircumference]);

  const hoveredItem = useMemo(() => {
    if (!hoveredLevel) return null;
    return computedBloomData.items.find((item) => item.id === hoveredLevel) || null;
  }, [hoveredLevel, computedBloomData]);

  // Reset toàn bộ thống kê và biểu đồ mỗi khi chuyển đổi tài khoản người dùng
  useEffect(() => {
    setStatsSummary({ textbooksIndexed: 0, totalGenerated: 0 });
    setRecentActivity([]);
    setBloomDistribution([
      { level: 'Nhận biết (Remember)', percent: 0, count: 0, color: 'bg-sky-500' },
      { level: 'Thông hiểu (Understand)', percent: 0, count: 0, color: 'bg-[#008689]' },
      { level: 'Vận dụng (Apply)', percent: 0, count: 0, color: 'bg-teal-600' },
      { level: 'Phân tích (Analyze)', percent: 0, count: 0, color: 'bg-amber-500' }
    ]);
  }, [currentUser?.id]);

  useEffect(() => {
    let isMounted = true;
    if (!currentUser?.id) {
      setStatsSummary({ textbooksIndexed: 0, totalGenerated: 0 });
      setRecentActivity([]);
      return;
    }

    const uid = currentUser.id;
    const userDocsKey = `quizgen_uploaded_documents_${uid}`;
    const userExamsKey = `quizgen_saved_exams_${uid}`;

    // 1. Thống kê theo đúng tài khoản người dùng hiện tại
    try {
      const savedDocs = JSON.parse(localStorage.getItem(userDocsKey) || '[]');
      const validDocs = savedDocs.filter((d: any) => d && d.id && !d.is_shared);
      const savedExams = JSON.parse(localStorage.getItem(userExamsKey) || '[]');
      const totalExamQuestions = savedExams.reduce((sum: number, e: any) => sum + (e.questionCount || e.questions?.length || 0), 0);
      const totalGen = Math.max(approvedCount + pendingReviewCount, computedBloomData.total, totalExamQuestions);

      setStatsSummary({
        textbooksIndexed: validDocs.length,
        totalGenerated: totalGen
      });

      // Tự động sinh danh sách hoạt động gần đây từ Kho Đề & Giáo trình thực tế của đúng tài khoản này
      const activities: any[] = [];
      savedExams.forEach((ex: any, idx: number) => {
        activities.push({
          id: ex.id || `act-ex-${idx}`,
          action: 'Đã đóng gói Đề thi',
          subject: `${ex.subject || 'Môn học'} (${ex.questionCount || ex.questions?.length || 0} câu · ${ex.examCodeCount || 4} mã đề)`,
          time: ex.createdAt || 'Hôm nay',
          status: 'Hoàn tất'
        });
      });
      validDocs.forEach((d: any, idx: number) => {
        activities.push({
          id: d.id || `act-doc-${idx}`,
          action: 'Đã nạp giáo trình',
          subject: `${d.name} (${d.totalPages || 0} trang)`,
          time: d.uploadedAt || 'Hôm nay',
          status: 'Sẵn sàng'
        });
      });
      if (activities.length > 0) {
        setRecentActivity(activities.slice(0, 5));
      } else {
        setRecentActivity([]);
      }
    } catch {}

    // 2. Đồng bộ số liệu chính xác từ Server Microservice (kể cả khi mở trên thiết bị/trình duyệt khác)
    const safeUid = normalizeAllowlistedAscii(uid, 128);
    if (!safeUid) return;
    const summaryUrl = new URL(`${API_BASE}/dashboard/summary`, window.location.origin);
    summaryUrl.searchParams.set('user_id', safeUid);
    const examsUrl = new URL(`${API_BASE}/exams`, window.location.origin);
    examsUrl.searchParams.set('user_id', safeUid);
    const wsSyncUrl = new URL(`${API_BASE}/exams/workspace/sync`, window.location.origin);
    wsSyncUrl.searchParams.set('user_id', safeUid);

    Promise.all([
      apiClient
        .fetch(summaryUrl.toString(), { headers: { 'X-User-Id': safeUid } })
        .then(async (res) => (res.ok ? res.json() : null))
        .catch(() => null),
      apiClient
        .fetch(examsUrl.toString(), { headers: { 'X-User-Id': safeUid } })
        .then(async (res) => (res.ok ? res.json() : null))
        .catch(() => null),
      apiClient
        .fetch(wsSyncUrl.toString(), { headers: { 'X-User-Id': safeUid } })
        .then(async (res) => (res.ok ? res.json() : null))
        .catch(() => null),
    ])
      .then(([summaryRes, examsRes, wsRes]) => {
        if (!isMounted) return;
        const d = summaryRes?.data;
        const examsList = Array.isArray(examsRes)
          ? examsRes
          : Array.isArray(examsRes?.exams)
          ? examsRes.exams
          : null;
        if (examsList !== null) {
          setServerSavedExams(examsList);
          try {
            if (examsList.length > 0) {
              localStorage.setItem(userExamsKey, JSON.stringify(examsList));
            }
          } catch {}
        }

        const wsQuestions = Array.isArray(wsRes?.questions) ? wsRes.questions : [];
        const wsCount = wsQuestions.length;

        const examQCount = (examsList || []).reduce(
          (sum: number, e: any) => sum + Number(e?.questionCount || e?.questions?.length || 0),
          0
        );
        const serverMaxGen = Math.max(examQCount, wsCount, Number(d?.stats?.totalGenerated || 0));

        setStatsSummary((prev) => ({
          textbooksIndexed: d?.stats?.textbooksIndexed ?? prev.textbooksIndexed,
          totalGenerated: Math.max(prev.totalGenerated, serverMaxGen),
        }));

        if (Array.isArray(d?.sharedDocuments)) {
          setServerSharedBooks(d.sharedDocuments);
        }
      })
      .catch(() => {});

    return () => {
      isMounted = false;
    };
  }, [currentUser?.id, approvedCount, pendingReviewCount, computedBloomData.total, dashboardRefreshTick]);

  const libraryShortcutBooks = useMemo(() => {
    if (serverSharedBooks.length > 0) {
      // Chỉ hiển thị tối đa 4 giáo trình tiêu biểu/gần nhất trên màn hình tổng quan
      return serverSharedBooks.slice(0, 4).map((b) => ({
        id: b.id,
        name: b.name,
        subject: b.subject || 'Khoa Chuyên Ngành',
        totalPages: b.totalPages || 100,
        author: b.authorName || 'Ngân hàng Dùng chung',
        tag: 'Dùng Chung'
      }));
    }
    // Chuẩn 2 giáo trình dùng chung thực tế từ hệ thống
    return [
      {
        id: 'tb-001',
        name: 'BAI GIANG Tu tuong HCM - LLCT.pdf',
        subject: 'Lý Luận Chính Trị & Triết Học',
        totalPages: 102,
        author: 'ThS. Hân Bích',
        tag: 'Dùng Chung'
      },
      {
        id: 'tb-002',
        name: '2018-Operating System Concepts-10th.pdf',
        subject: 'Hệ Điều Hành & Mạng Máy Tính',
        totalPages: 1278,
        author: 'TS. Hồ Anh Vũ',
        tag: 'Dùng Chung'
      }
    ];
  }, [serverSharedBooks]);

  const handleQuickUseBook = (bookId: string, bookName: string) => {
    try {
      localStorage.setItem('quizgen_selected_book_id', bookId);
      localStorage.setItem('quizgen_selected_book_name', bookName);
    } catch {}
    onNavigate('generate');
  };

  const handleOpenLibrary = () => {
    try {
      localStorage.setItem('quizgen_textbook_tab', 'library');
    } catch {}
    onNavigate('upload');
  };

  const roleHeaderConfig = {
    student: {
      badge: 'Cổng Học sinh / Sinh viên',
      title: 'Không gian Ôn tập & Thi thử Miễn phí',
      subtitle: 'Tham gia lớp học tập, làm bài thi thử và hỏi đáp cùng Quanta Student AI.'
    },
    lecturer: {
      badge: 'Không gian Biên soạn Giảng viên',
      title: 'Không gian Khảo thí & Biên soạn Học thuật',
      subtitle:
        'Tải lên giáo trình môn học, cấu hình ma trận Bloom và đối soát trích dẫn trước khi gửi đề thi lên Bộ môn.'
    },
    head_of_department: {
      badge: 'Bảng điều khiển Trưởng Bộ môn (HOD)',
      title: 'Tổng quan Kiểm định & Phê duyệt Học thuật',
      subtitle:
        'Thẩm định chất lượng câu hỏi do Giảng viên biên soạn, kiểm tra độ phủ chuẩn đầu ra Bloom và khóa mã đề thi chính thức.'
    },
    admin: {
      badge: 'Trung tâm Khảo thí & Quản trị Hệ thống',
      title: 'Giám sát Khảo thí, In ấn OMR & Hạ tầng AI',
      subtitle:
        'Quản lý xuất bản đề thi PDF/OMR 50 câu, đóng gói chuẩn LMS QTI 2.1, theo dõi hạn ngạch AI và nhật ký kiểm toán.'
    }
  }[role];

  const kpiCards =
    role === 'lecturer'
      ? [
          {
            label: 'Giáo trình đã nạp',
            value: String(statsSummary.textbooksIndexed),
            sub: 'Tài liệu cá nhân sẵn sàng sinh đề',
            icon: UploadCloud,
            color: 'text-[#008689]',
            bg: 'bg-[#cbf0ee]',
            cardBg: 'bg-[#f0faf9]',
            cardBorder: 'border-[#bdeae7]',
            arrowBg: 'bg-[#d0f2f0] text-[#008689]',
            targetScreen: 'upload' as ScreenId,
            badge: null
          },
          {
            label: 'Tổng câu hỏi đã tạo',
            value: String(statsSummary.totalGenerated),
            sub: 'Sinh tự động từ nội dung giáo trình',
            icon: Sparkles,
            color: 'text-blue-600',
            bg: 'bg-blue-100',
            cardBg: 'bg-[#eff6ff]',
            cardBorder: 'border-blue-200/80',
            arrowBg: 'bg-blue-100 text-blue-600',
            targetScreen: 'generate' as ScreenId,
            badge: null
          },
          {
            label: 'Câu hỏi chờ đối soát',
            value: String(pendingReviewCount),
            valueColor: pendingReviewCount > 0 ? 'text-amber-600' : 'text-slate-800',
            sub: pendingReviewCount > 0 ? 'Cần kiểm tra trích dẫn & gửi duyệt' : 'Chưa có câu hỏi chờ duyệt ở Bước 3',
            icon: CheckSquare,
            color: 'text-amber-600',
            bg: 'bg-amber-100',
            cardBg: 'bg-[#fffbeb]',
            cardBorder: 'border-amber-200/80',
            arrowBg: 'bg-amber-100 text-amber-600',
            targetScreen: 'review' as ScreenId,
            badge: pendingReviewCount > 0 ? {
              text: 'Cần đối soát',
              className: 'bg-amber-100 text-amber-800 border-amber-300'
            } : null
          },
          {
            label: 'Đề thi đã lưu',
            value: (() => {
              let count = 0;
              if (serverSavedExams !== null) {
                count = serverSavedExams.length;
              } else {
                try {
                  const savedList = JSON.parse((currentUser?.id ? localStorage.getItem(`quizgen_saved_exams_${currentUser.id}`) : null) || '[]');
                  count = Array.isArray(savedList) ? savedList.length : 0;
                } catch {}
              }
              return String(count > 0 ? count : (approvedCount > 0 ? 1 : 0));
            })(),
            sub: (() => {
              let count = 0;
              if (serverSavedExams !== null) {
                count = serverSavedExams.length;
              } else {
                try {
                  const savedList = JSON.parse((currentUser?.id ? localStorage.getItem(`quizgen_saved_exams_${currentUser.id}`) : null) || '[]');
                  count = Array.isArray(savedList) ? savedList.length : 0;
                } catch {}
              }
              return (count > 0 || approvedCount > 0)
                ? 'Đề thi sẵn sàng xuất Word, PDF, OMR'
                : 'Chưa có đề thi được lưu ở Bước 4';
            })(),
            icon: Database,
            color: 'text-purple-600',
            bg: 'bg-purple-100',
            cardBg: 'bg-[#faf5ff]',
            cardBorder: 'border-purple-200/80',
            arrowBg: 'bg-purple-100 text-purple-600',
            targetScreen: 'bank' as ScreenId,
            badge: null
          }
        ]
      : role === 'head_of_department'
      ? [
          {
            label: 'Đề thi chờ phê duyệt',
            value: String(pendingReviewCount),
            sub: 'Đề thi do Giảng viên bộ môn gửi lên',
            icon: ShieldCheck,
            color: 'text-amber-600',
            bg: 'bg-amber-50',
            badge: {
              text: 'Action Required',
              className: 'bg-amber-100 text-amber-800 border-amber-300'
            }
          },
          {
            label: 'Độ phủ chuẩn đầu ra (Bloom)',
            value: approvedCount > 0 ? '100%' : '0%',
            sub: 'Đạt chuẩn ma trận nhận thức Bộ môn',
            icon: Award,
            color: 'text-[#008689]',
            bg: 'bg-[#e6f4f4]',
            badge: null
          },
          {
            label: 'Giảng viên đã nộp đề',
            value: approvedCount > 0 ? '1 / 1' : '0 / 0',
            sub: 'Kỳ thi Học kỳ 1 — Năm học 2026',
            icon: Users,
            color: 'text-emerald-600',
            bg: 'bg-emerald-50',
            badge: null
          },
          {
            label: 'Ngân hàng đề thi bộ môn',
            value: String(approvedCount),
            sub: 'Câu hỏi đã phê duyệt & khóa mã đề',
            icon: Database,
            color: 'text-[#008689]',
            bg: 'bg-[#e6f4f4]',
            badge: null
          }
        ]
      : [
          {
            label: 'Quota AI còn lại',
            value: '84,500',
            sub: 'Tokens Gemini 2.5 Flash / Qdrant',
            icon: Cpu,
            color: 'text-[#008689]',
            bg: 'bg-[#e6f4f4]',
            badge: null
          },
          {
            label: 'Số bản ghi Audit Logs hôm nay',
            value: String(JSON.parse(localStorage.getItem('quizgen_security_audit_logs') || '[]').filter((l: any) => l && l.id !== 'audit-init-1' && l.id !== 'audit-init-2').length),
            sub: '0 cảnh báo truy cập trái phép',
            icon: Lock,
            color: 'text-indigo-600',
            bg: 'bg-indigo-50',
            badge: null
          },
          {
            label: 'Đề thi đã đóng gói OMR',
            value: String(approvedCount > 0 ? 1 : 0),
            sub: 'Sẵn sàng in ấn & xuất QTI 2.1',
            icon: FileCheck2,
            color: 'text-emerald-600',
            bg: 'bg-emerald-50',
            badge: null
          },
          {
            label: 'Trạng thái cụm 8 Microservices',
            value: '100% Healthy',
            sub: 'API Gateway, Auth, RAG, Exam, OMR',
            icon: Activity,
            color: 'text-emerald-600',
            bg: 'bg-emerald-50',
            badge: {
              text: '100% Healthy',
              className: 'bg-emerald-100 text-emerald-800 border-emerald-300'
            }
          }
        ];

  return (
    <div className="flex-1 overflow-y-auto overflow-x-hidden p-3 sm:p-5 lg:p-6 space-y-4 sm:space-y-6 w-full max-w-full">
      {/* Clean Welcome Banner / Festive Seasonal Hero Banner (Theo đúng ảnh mẫu) */}
      <div
        className={`rounded-2xl border p-4 sm:p-6 shadow-xs flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4 relative overflow-hidden transition-all duration-300 ${
          activeThemeId === 'spring'
            ? 'bg-gradient-to-r from-[#FFF8E9] via-[#FFF1F2] to-[#FFF8E9] border-[#E7B947]/60'
            : activeThemeId === 'summer'
            ? 'bg-gradient-to-r from-[#EAFBFF] via-white to-[#EAFBFF] border-[#26B9D5]/40'
            : activeThemeId === 'autumn'
            ? 'bg-gradient-to-r from-[#FFF3DF] via-white to-[#FFF3DF] border-[#E9B85D]/45'
            : activeThemeId === 'winter'
            ? 'bg-gradient-to-r from-[#F3FAFF] via-white to-[#F3FAFF] border-[#C8E8FA]'
            : activeThemeId === 'victory_30_4'
            ? 'bg-gradient-to-r from-[#FFF3D1] via-white to-[#FFF3D1] border-[#E7B947]/50'
            : activeThemeId === 'national_day_2_9'
            ? 'bg-gradient-to-r from-[#FFF7E6] via-white to-[#FFF7E6] border-[#E7B947]/50'
            : 'bg-gradient-to-r from-[#d0f2f0] via-[#ebfaf9] to-white border-[#b2e5e7]/80'
        }`}
      >
        {/* Minimalist Seasonal Artwork Accent Fade matching Popup Theme Cards */}
        {activeThemeId !== 'default' && currentTheme?.cardImage && (
          <div
            className="absolute inset-y-0 right-0 w-72 sm:w-96 pointer-events-none select-none hidden md:block overflow-hidden"
            aria-hidden="true"
          >
            <img
              src={currentTheme.cardImage}
              alt=""
              className="w-full h-full object-cover object-center opacity-35"
              style={{
                maskImage: 'linear-gradient(to left, rgba(0,0,0,0.95) 0%, rgba(0,0,0,0.35) 55%, transparent 100%)',
                WebkitMaskImage: 'linear-gradient(to left, rgba(0,0,0,0.95) 0%, rgba(0,0,0,0.35) 55%, transparent 100%)',
              }}
            />
          </div>
        )}

        <div className="flex items-center gap-4 relative z-10">
          {/* Document Sheet Graphic with Checkmark Circle */}
          <div className="hidden sm:flex relative w-12 h-14 bg-white/95 rounded-xl shadow-xs border border-teal-100 flex-col justify-center px-2.5 space-y-1.5 shrink-0">
            <div className="w-4 h-1 bg-slate-200 rounded-full" />
            <div className="w-7 h-1 bg-slate-200 rounded-full" />
            <div className="w-5 h-1 bg-slate-200 rounded-full" />
            <div className="absolute -bottom-1 -right-1 w-5 h-5 rounded-full bg-emerald-500 text-white flex items-center justify-center shadow-xs border-2 border-white">
              <Check className="w-3 h-3 stroke-[3]" />
            </div>
          </div>

          <div className="space-y-1">
            <div
              className={`inline-flex items-center gap-2 text-xs font-bold px-3 py-0.5 rounded-full ${
                activeThemeId === 'spring'
                  ? 'text-[#B82025] bg-[#FFF8E9] border border-[#E7B947]/60'
                  : activeThemeId === 'summer'
                  ? 'text-[#087EAD] bg-[#EAFBFF] border border-[#26B9D5]/40'
                  : activeThemeId === 'autumn'
                  ? 'text-[#B85C38] bg-[#FFF3DF] border border-[#E9B85D]/50'
                  : activeThemeId === 'winter'
                  ? 'text-[#2563A6] bg-[#F3FAFF] border border-[#C8E8FA]'
                  : activeThemeId === 'victory_30_4' || activeThemeId === 'national_day_2_9'
                  ? 'text-[#DA251D] bg-[#FFF3D1] border border-[#E7B947]/60'
                  : 'text-[#007d80] bg-[#cbf0ee]'
              }`}
            >
              <span>{roleHeaderConfig.badge}</span>
            </div>
            <h2 className="text-lg sm:text-xl font-extrabold text-slate-800 pt-0.5">{roleHeaderConfig.title}</h2>
            <p className="text-xs sm:text-sm max-w-2xl font-medium">
              {activeThemeId === 'spring' ? (
                <span className="text-[#8F171C]">
                  Chào mừng Xuân Đinh Mùi 2027. 🧧 Kính chúc quý thầy cô sức khỏe, thành công và nhiều may mắn!
                </span>
              ) : activeThemeId === 'summer' ? (
                <span className="text-[#087EAD]">
                  Chào đón mùa hè rực rỡ! ☀️ Khơi nguồn tri thức – Bứt phá sáng tạo – Chinh phục những mục tiêu mới!
                </span>
              ) : activeThemeId === 'autumn' ? (
                <span className="text-[#B85C38]">
                  Chào mùa thu tri thức! 🍂 Thu hoạch kiến thức – Gặt hái thành công – Không ngừng phát triển!
                </span>
              ) : activeThemeId === 'winter' ? (
                <span className="text-[#2563A6]">
                  Chào mùa đông! ❄️ Giữ lửa đam mê – Vững bước tri thức – Chinh phục những đỉnh cao mới!
                </span>
              ) : activeThemeId === 'victory_30_4' ? (
                <span className="text-[#DA251D]">
                  Kỷ niệm Ngày Giải phóng miền Nam, thống nhất đất nước 30/4 (30/04/1975 – 30/04/2027). ⭐ Tự hào lịch sử – Tiếp bước tương lai – Phát triển tri thức Việt Nam!
                </span>
              ) : activeThemeId === 'national_day_2_9' ? (
                <span className="text-[#DA251D]">
                  Chào mừng Quốc khánh nước Cộng hòa Xã hội Chủ nghĩa Việt Nam 2/9 (02/09/1945 – 02/09/2027). 🇻🇳 Độc lập – Tự do – Hạnh phúc. Tự hào Việt Nam, vững bước tương lai!
                </span>
              ) : (
                <span className="text-slate-500">{roleHeaderConfig.subtitle}</span>
              )}
            </p>
          </div>
        </div>

        <div className="flex flex-col sm:flex-row sm:flex-wrap items-stretch sm:items-center gap-2 sm:gap-2.5 shrink-0 relative z-10">
          {role === 'lecturer' && (
            <>
              <button
                type="button"
                data-testid="dashboard-hero-upload-btn"
                onClick={() => onNavigate('upload')}
                className={`flex items-center justify-center gap-2 px-4 py-2.5 text-white font-bold text-xs sm:text-sm rounded-xl transition-colors shadow-xs w-full sm:w-auto ${
                  activeThemeId === 'spring'
                    ? 'bg-[#B82025] hover:bg-[#8F171C]'
                    : activeThemeId === 'summer'
                    ? 'bg-[#087EAD] hover:bg-[#066890]'
                    : activeThemeId === 'autumn'
                    ? 'bg-[#B85C38] hover:bg-[#9B4C2D]'
                    : activeThemeId === 'winter'
                    ? 'bg-[#2563A6] hover:bg-[#1E4E85]'
                    : activeThemeId === 'victory_30_4' || activeThemeId === 'national_day_2_9'
                    ? 'bg-[#DA251D] hover:bg-[#8F171C]'
                    : 'bg-[#008689] hover:bg-[#006f72]'
                }`}
              >
                <BookOpen className="w-4 h-4" />
                Nạp Giáo trình Mới
              </button>
              <button
                type="button"
                data-testid="dashboard-hero-generate-btn"
                onClick={() => onNavigate('generate')}
                className={`flex items-center justify-center gap-2 px-4 py-2.5 bg-white/95 hover:bg-slate-50 border font-bold text-xs sm:text-sm rounded-xl transition-colors shadow-xs w-full sm:w-auto ${
                  activeThemeId === 'spring'
                    ? 'border-[#E7B947] text-[#B82025]'
                    : activeThemeId === 'summer'
                    ? 'border-[#26B9D5] text-[#087EAD]'
                    : activeThemeId === 'autumn'
                    ? 'border-[#E9B85D] text-[#B85C38]'
                    : activeThemeId === 'winter'
                    ? 'border-[#78BDE8] text-[#2563A6]'
                    : activeThemeId === 'victory_30_4' || activeThemeId === 'national_day_2_9'
                    ? 'border-[#FFCD00] text-[#DA251D]'
                    : 'border-slate-200 text-slate-700'
                }`}
              >
                <Sparkles className={`w-4 h-4 ${
                  activeThemeId === 'spring'
                    ? 'text-[#E7B947]'
                    : activeThemeId === 'summer'
                    ? 'text-[#FFD166]'
                    : activeThemeId === 'autumn'
                    ? 'text-[#D98E36]'
                    : activeThemeId === 'winter'
                    ? 'text-[#78BDE8]'
                    : activeThemeId === 'victory_30_4' || activeThemeId === 'national_day_2_9'
                    ? 'text-[#FFCD00]'
                    : 'text-[#008689]'
                }`} />
                Sinh Đề Thi AI
              </button>
            </>
          )}
          {role === 'head_of_department' && (
            <>
              <button
                type="button"
                data-testid="dashboard-hero-hod-review-btn"
                onClick={() => onNavigate('review')}
                className="flex items-center justify-center gap-2 px-4 py-2.5 bg-[#008689] hover:bg-[#006f72] text-white font-semibold text-xs sm:text-sm rounded-lg transition-colors w-full sm:w-auto"
              >
                <ShieldCheck className="w-4 h-4" />
                Duyệt Đề thi Bộ môn ({pendingReviewCount})
              </button>
              <button
                type="button"
                data-testid="dashboard-hero-hod-bank-btn"
                onClick={() => onNavigate('bank')}
                className="flex items-center justify-center gap-2 px-4 py-2.5 bg-slate-100 hover:bg-slate-200 text-slate-700 font-semibold text-xs sm:text-sm rounded-lg transition-colors w-full sm:w-auto"
              >
                <Database className="w-4 h-4 text-[#008689]" />
                Ngân hàng Đề Bộ môn
              </button>
            </>
          )}
          {role === 'admin' && (
            <>
              <button
                type="button"
                data-testid="dashboard-hero-admin-review-btn"
                onClick={() => onNavigate('review')}
                className="flex items-center justify-center gap-2 px-4 py-2.5 bg-[#008689] hover:bg-[#006f72] text-white font-semibold text-xs sm:text-sm rounded-lg transition-colors w-full sm:w-auto"
              >
                <FileCheck2 className="w-4 h-4" />
                Giám sát & Xuất bản OMR / QTI
              </button>
              <button
                type="button"
                data-testid="dashboard-hero-admin-bank-btn"
                onClick={() => onNavigate('bank')}
                className="flex items-center justify-center gap-2 px-4 py-2.5 bg-slate-100 hover:bg-slate-200 text-slate-700 font-semibold text-xs sm:text-sm rounded-lg transition-colors w-full sm:w-auto"
              >
                <Database className="w-4 h-4 text-[#008689]" />
                Kho Khảo thí Tập trung
              </button>
            </>
          )}
        </div>
      </div>

      {/* Role-Specific 4 KPI Stat Cards (AC-1.2) */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
        {kpiCards.map((stat: any, idx) => {
          const Icon = stat.icon;
          return (
            <div
              key={idx}
              onClick={() => {
                if (stat.targetScreen) {
                  onNavigate(stat.targetScreen);
                }
              }}
              className={`${stat.targetScreen ? 'cursor-pointer hover:shadow-md hover:scale-[1.01] transition-all' : ''} ${
                activeThemeId === 'spring'
                  ? 'bg-[#FFF8E9]'
                  : activeThemeId === 'summer'
                  ? 'bg-[#EAFBFF]'
                  : activeThemeId === 'autumn'
                  ? 'bg-[#FFF3DF]'
                  : activeThemeId === 'winter'
                  ? 'bg-[#F3FAFF]'
                  : activeThemeId === 'victory_30_4'
                  ? 'bg-[#FFF3D1]'
                  : activeThemeId === 'national_day_2_9'
                  ? 'bg-[#FFF7E6]'
                  : stat.cardBg || 'bg-white'
              } rounded-2xl p-4 sm:p-5 border ${
                activeThemeId === 'spring'
                  ? 'border-[#E7B947]/60'
                  : activeThemeId === 'summer'
                  ? 'border-[#26B9D5]/50'
                  : activeThemeId === 'autumn'
                  ? 'border-[#E9B85D]/60'
                  : activeThemeId === 'winter'
                  ? 'border-[#C8E8FA]'
                  : activeThemeId === 'victory_30_4' || activeThemeId === 'national_day_2_9'
                  ? 'border-[#E7B947]/60'
                  : stat.cardBorder || 'border-slate-200'
              } shadow-xs flex flex-col justify-between relative overflow-hidden`}
            >
              {/* Cụm hoa mai vàng nở rộ góc dưới thẻ KPI */}
              <ThemeKpiFlowerCorner themeId={activeThemeId} />
              <div className="flex items-center gap-2.5">
                <div
                  className={`w-9 h-9 rounded-xl ${stat.bg} flex items-center justify-center shrink-0`}
                >
                  <Icon className={`w-4 h-4 ${stat.color}`} />
                </div>
                <p className="text-xs font-bold text-slate-700 uppercase tracking-wider truncate">
                  {stat.label}
                </p>
              </div>

              <div className="mt-4 flex items-center justify-between">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className={`text-2xl sm:text-3xl font-extrabold ${stat.valueColor || 'text-slate-800'}`}>
                    {stat.value}
                  </span>
                  {stat.badge && (
                    <span
                      className={`text-[11px] font-bold px-2.5 py-0.5 rounded-full ${stat.badge.className}`}
                    >
                      {stat.badge.text}
                    </span>
                  )}
                </div>

                <div
                  className={`w-7 h-7 rounded-full ${stat.arrowBg || 'bg-slate-100 text-slate-600'} flex items-center justify-center shrink-0`}
                >
                  <ArrowRight className="w-3.5 h-3.5" />
                </div>
              </div>

              <p className="text-xs text-slate-400 mt-2">{stat.sub}</p>
            </div>
          );
        })}
      </div>

      {/* Lối tắt Thư Viện Giáo Trình - 1-Chạm Sinh Đề Tức Thì */}
      {role === 'lecturer' && (
        <div className="bg-white rounded-3xl border border-slate-200/90 p-4 sm:p-5 shadow-xs space-y-3.5">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-slate-100">
            <div className="flex items-center gap-3 min-w-0">
              <div className="w-10 h-10 rounded-2xl bg-teal-50 text-[#008689] border border-teal-200 flex items-center justify-center shrink-0 shadow-2xs">
                <BookOpen className="w-5 h-5" />
              </div>
              <div className="min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                  <h3 className="text-sm sm:text-base font-extrabold text-slate-800 truncate">
                    Lối Tắt Thư Viện Giáo Trình
                  </h3>
                  <span className="px-2 py-0.5 rounded-full text-[10px] font-black bg-teal-100 text-teal-800 uppercase tracking-wider">
                    Sinh Đề 1-Chạm
                  </span>
                </div>
                <p className="text-xs text-slate-500 mt-0.5 truncate">
                  Chọn nhanh giáo trình chuẩn dưới đây để lập tức sinh câu hỏi trắc nghiệm mà không cần nạp lại tài liệu.
                </p>
              </div>
            </div>

            <button
              type="button"
              data-testid="dashboard-library-open-btn"
              onClick={handleOpenLibrary}
              className="px-3.5 py-1.5 rounded-xl border border-teal-200 bg-teal-50/70 hover:bg-teal-100 text-[#008689] font-bold text-xs transition-colors cursor-pointer flex items-center gap-1.5 shrink-0 self-start sm:self-auto"
            >
              <span>Vào Thư Viện Tra Cứu ({serverSharedBooks.length || '54'} giáo trình)</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>

          {/* Shortcut Cards (Chỉ hiển thị 4 giáo trình tiêu biểu) */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            {libraryShortcutBooks.map((book: any, idx: number) => (
              <div
                key={book.id || idx}
                className="p-3.5 rounded-2xl border border-slate-200/90 hover:border-[#008689] bg-gradient-to-b from-white to-slate-50/40 hover:shadow-xs transition-all flex flex-col justify-between space-y-3 group"
              >
                <div className="space-y-1.5">
                  <div className="flex items-start justify-between gap-2">
                    <div className="w-8 h-8 rounded-xl bg-teal-50 text-[#008689] flex items-center justify-center shrink-0 group-hover:scale-105 transition-transform">
                      <FileText className="w-4 h-4" />
                    </div>
                    <span className="px-2 py-0.5 rounded-md text-[9px] font-bold bg-slate-100 text-slate-600 border border-slate-200 font-mono">
                      {book.tag || 'Sẵn sàng'}
                    </span>
                  </div>

                  <div>
                    <h4
                      className="font-extrabold text-xs text-slate-900 group-hover:text-[#008689] transition-colors line-clamp-2 leading-snug"
                      title={book.name}
                    >
                      {book.name}
                    </h4>
                    <p className="text-[11px] text-slate-500 font-medium mt-1 truncate">
                      {book.subject || book.author || 'Môn học chuyên ngành'}
                    </p>
                    <p className="text-[10px] text-slate-400 font-mono mt-0.5">
                      {book.totalPages || 120} trang
                    </p>
                  </div>
                </div>

                <button
                  type="button"
                  data-testid={`dashboard-library-use-btn-${book.id || idx}`}
                  data-doc-id={book.id}
                  onClick={() => handleQuickUseBook(book.id, book.name)}
                  className="w-full py-2 rounded-xl bg-[#008689] hover:bg-[#007073] text-white font-bold text-xs shadow-xs hover:shadow-sm transition-all cursor-pointer flex items-center justify-center gap-1.5"
                >
                  <Sparkles className="w-3.5 h-3.5 text-amber-200" />
                  <span>Dùng Sinh Đề Ngay</span>
                </button>
              </div>
            ))}
          </div>

          {serverSharedBooks.length > 4 && (
            <div className="pt-2 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs text-slate-500 border-t border-slate-100">
              <span className="text-[11px] text-slate-400">
                Hiển thị 4 giáo trình tiêu biểu. Kho đang lưu trữ <strong>{serverSharedBooks.length}</strong> giáo trình chuẩn.
              </span>
              <button
                type="button"
                data-testid="dashboard-library-view-more-btn"
                onClick={handleOpenLibrary}
                className="text-[#008689] hover:underline font-bold text-xs flex items-center gap-1 cursor-pointer self-start sm:self-auto"
              >
                <span>Xem thêm {serverSharedBooks.length - 4} giáo trình khác trong Kho</span>
                <ArrowRight className="w-3 h-3" />
              </button>
            </div>
          )}
        </div>
      )}

      {/* Main Content Split: Quick Workflow Steps & Bloom Distribution */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 sm:gap-6">
        {/* Workflow Quick Navigation */}
        <div className="lg:col-span-5 bg-white rounded-2xl border border-slate-200 p-4 sm:p-6 shadow-xs flex flex-col justify-between">
          <div>
            <div className="flex items-center gap-3 mb-4">
              <div className="w-8 h-8 rounded-xl bg-[#cbf0ee] text-[#008689] flex items-center justify-center shrink-0">
                <Calendar className="w-4 h-4" />
              </div>
              <div>
                <h3 className="text-sm sm:text-base font-bold text-slate-800">
                  {role === 'lecturer'
                    ? 'Quy trình Biên soạn Đề thi (4 bước)'
                    : role === 'head_of_department'
                    ? 'Quy trình Thẩm định & Khóa Đề thi Bộ môn'
                    : 'Quy trình Xuất bản Khảo thí & Đóng gói LMS'}
                </h3>
                <p className="text-xs text-slate-500 mt-0.5">
                  {role === 'lecturer'
                    ? 'Chọn nhanh tác vụ biên soạn và đối soát học thuật'
                    : role === 'head_of_department'
                    ? 'Kiểm tra trích dẫn giáo trình, phê duyệt câu hỏi hoặc yêu cầu giảng viên hiệu chỉnh'
                    : 'Chế độ chỉ đọc bảo toàn nội dung học thuật và kết xuất gói in ấn OMR / QTI 2.1'}
                </p>
              </div>
            </div>

            {role === 'lecturer' ? (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                {[
                  {
                    stepNum: '1',
                    step: 'Bước 1',
                    title: 'Nạp Giáo trình PDF/DOCX',
                    desc: 'Đọc hiểu và trích xuất nội dung giáo trình',
                    screen: 'upload' as ScreenId,
                    circleStyle: 'bg-[#d7f3f2] text-[#008689]',
                    arrowStyle: 'bg-[#d7f3f2] text-[#008689]',
                    stepTagColor: 'text-[#008689]',
                  },
                  {
                    stepNum: '2',
                    step: 'Bước 2',
                    title: 'Cấu hình Ma trận Bloom',
                    desc: 'Thiết lập tỷ lệ 4 mức độ nhận thức AI',
                    screen: 'generate' as ScreenId,
                    circleStyle: 'bg-blue-100 text-blue-600',
                    arrowStyle: 'bg-blue-100 text-blue-600',
                    stepTagColor: 'text-blue-600',
                  },
                  {
                    stepNum: '3',
                    step: 'Bước 3',
                    title: 'Đối soát & Biên tập Đề',
                    desc: `Kiểm tra ${pendingReviewCount} câu hỏi chờ gửi duyệt`,
                    screen: 'review' as ScreenId,
                    circleStyle: 'bg-amber-100 text-amber-700',
                    arrowStyle: 'bg-amber-100 text-amber-700',
                    stepTagColor: 'text-amber-700',
                  },
                  {
                    stepNum: '4',
                    step: 'Bước 4',
                    title: 'Đóng gói & Xuất Đề Thi',
                    desc: 'Xuất bản Word (.docx), In PDF OMR và gói LMS',
                    screen: 'bank' as ScreenId,
                    circleStyle: 'bg-purple-100 text-purple-700',
                    arrowStyle: 'bg-purple-100 text-purple-700',
                    stepTagColor: 'text-purple-700',
                  },
                ].map((item, i) => {
                  return (
                    <button
                      type="button"
                      data-testid={`dashboard-workflow-step-btn-${item.screen}`}
                      key={i}
                      onClick={() => onNavigate(item.screen)}
                      className="group text-left p-3.5 rounded-2xl border border-slate-200/90 bg-white hover:border-[#008689]/40 hover:bg-slate-50/60 transition-all flex items-center justify-between shadow-2xs hover:shadow-xs gap-3"
                    >
                      <div className="flex items-center gap-3 min-w-0">
                        <div
                          className={`w-8 h-8 rounded-full ${item.circleStyle} font-extrabold text-sm flex items-center justify-center shrink-0`}
                        >
                          {item.stepNum}
                        </div>
                        <div className="min-w-0">
                          <span
                            className={`block text-[10px] font-bold uppercase tracking-wider ${item.stepTagColor}`}
                          >
                            {item.step}
                          </span>
                          <h4 className="text-xs font-bold text-slate-800 truncate group-hover:text-[#008689] transition-colors">
                            {item.title}
                          </h4>
                          <p className="text-[11px] text-slate-400 truncate">
                            {item.desc}
                          </p>
                        </div>
                      </div>

                      <div
                        className={`w-6 h-6 rounded-full ${item.arrowStyle} flex items-center justify-center shrink-0 group-hover:translate-x-0.5 transition-transform`}
                      >
                        <ArrowRight className="w-3.5 h-3.5" />
                      </div>
                    </button>
                  );
                })}
              </div>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <button
                  type="button"
                  data-testid="dashboard-review-shortcut-btn"
                  onClick={() => onNavigate('review')}
                  className="group text-left p-4 rounded-lg border border-slate-200 hover:border-[#008689] hover:bg-slate-50/70 transition-all flex flex-col justify-between"
                >
                  <div>
                    <span className="text-[11px] font-bold text-[#008689] uppercase">
                      {role === 'head_of_department' ? 'Thẩm định Học thuật' : 'Giám sát Khảo thí'}
                    </span>
                    <h4 className="text-sm font-bold text-slate-800 mt-0.5 group-hover:text-[#008689] transition-colors">
                      {role === 'head_of_department'
                        ? 'Phê duyệt & Trộn 4 Mã đề (101–104)'
                        : 'Kiểm tra Đề thi (Read-Only) & Xuất OMR'}
                    </h4>
                    <p className="text-xs text-slate-500 mt-1">
                      {role === 'head_of_department'
                        ? 'Phê duyệt Học thuật (HOD Approved), yêu cầu hiệu chỉnh hoặc khóa đề thi chính thức.'
                        : 'Xuất bản đề thi PDF + Phiếu trả lời trắc nghiệm OMR 50 câu và gói ZIP QTI 2.1.'}
                    </p>
                  </div>
                  <div className="mt-3 flex items-center gap-1 text-xs font-semibold text-[#008689]">
                    <span>Đi tới Không gian Duyệt</span>
                    <ArrowRight className="w-3.5 h-3.5 group-hover:translate-x-0.5 transition-transform" />
                  </div>
                </button>

                <button
                  type="button"
                  data-testid="dashboard-bank-shortcut-btn"
                  onClick={() => onNavigate('bank')}
                  className="group text-left p-4 rounded-lg border border-slate-200 hover:border-[#008689] hover:bg-slate-50/70 transition-all flex flex-col justify-between"
                >
                  <div>
                    <span className="text-[11px] font-bold text-[#008689] uppercase">
                      Lưu trữ & Kết xuất
                    </span>
                    <h4 className="text-sm font-bold text-slate-800 mt-0.5 group-hover:text-[#008689] transition-colors">
                      {role === 'head_of_department'
                        ? 'Ngân hàng Câu hỏi & Đề thi Bộ môn'
                        : 'Ngân hàng Dữ liệu Khảo thí Tập trung'}
                    </h4>
                    <p className="text-xs text-slate-500 mt-1">
                      {role === 'head_of_department'
                        ? `Tra cứu ${approvedCount} câu hỏi đã duyệt của toàn bộ giảng viên trong bộ môn.`
                        : 'Quản lý tập trung toàn bộ câu hỏi đã khóa và trích xuất đa định dạng (DOCX, PDF OMR, QTI).'}
                    </p>
                  </div>
                  <div className="mt-3 flex items-center gap-1 text-xs font-semibold text-[#008689]">
                    <span>Mở Ngân hàng Đề</span>
                    <ArrowRight className="w-3.5 h-3.5 group-hover:translate-x-0.5 transition-transform" />
                  </div>
                </button>
              </div>
            )}
          </div>

          {/* Recent Activity */}
          <div className="mt-6 pt-5 border-t border-slate-100">
            <h4 className="text-xs font-bold text-slate-500 uppercase tracking-wider mb-3">
              Hoạt động gần đây
            </h4>
            <div className="space-y-2.5">
              {recentActivity.length === 0 ? (
                <div className="py-4 text-center text-slate-400 text-xs">
                  Chưa có hoạt động nào được ghi nhận.
                </div>
              ) : (
                recentActivity.slice(0, 3).map((item) => (
                <div
                  key={item.id}
                  className="flex items-center justify-between text-xs py-1.5 border-b border-slate-100 last:border-0"
                >
                  <div className="truncate pr-4">
                    <span className="font-semibold text-slate-700">{item.action}: </span>
                    <span className="text-slate-500">{item.subject}</span>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <span className="text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded font-medium">
                      {item.status}
                    </span>
                    <span className="text-slate-400">{item.time}</span>
                  </div>
                </div>
              ))
              )}
            </div>
          </div>
        </div>

        {/* Bloom Cognitive Distribution – Donut + Smart Cards */}
        <div className="lg:col-span-7 bg-white rounded-2xl border border-slate-200 p-4 sm:p-6 shadow-xs flex flex-col justify-between">
          <div>
            {/* A. Header */}
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3.5 border-b border-slate-100">
              <div className="flex items-center gap-3 min-w-0">
                <div className="w-8 h-8 rounded-xl bg-purple-100 text-purple-600 flex items-center justify-center shrink-0 shadow-2xs">
                  <PieChart className="w-4 h-4" />
                </div>
                <div className="min-w-0">
                  <h3 className="text-sm sm:text-base font-bold text-slate-800 truncate">
                    Phân bố Thang đo Nhận thức Bloom
                  </h3>
                  <p className="text-xs text-slate-500 mt-0.5 truncate">
                    Tỷ lệ câu hỏi theo 4 mức độ nhận thức trong Ngân hàng Đề
                  </p>
                </div>
              </div>

              {/* Right: Total questions count badge */}
              <div className="flex items-center gap-2 shrink-0">
                <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-slate-50 border border-slate-200 text-slate-700 text-xs font-bold shadow-2xs">
                  <span className={`w-2 h-2 rounded-full ${computedBloomData.total > 0 ? 'bg-[#008689] animate-pulse' : 'bg-slate-300'}`} />
                  <span>Tổng số câu hỏi: <strong className="text-slate-900">{computedBloomData.total}</strong></span>
                </div>
              </div>
            </div>

            {/* B. Khu vực biểu đồ và thống kê (2 cột) */}
            <div className="grid grid-cols-1 md:grid-cols-12 gap-5 items-center pt-3 sm:pt-4">
              {/* Cột trái – Donut Chart */}
              <div className="md:col-span-5 flex flex-col items-center justify-center relative select-none">
                <div className="relative w-44 h-44 flex items-center justify-center">
                  {/* SVG Donut Chart */}
                  <svg
                    viewBox="0 0 180 180"
                    className="w-full h-full transform -rotate-90 transition-transform duration-500"
                  >
                    {/* Background ring if total === 0 */}
                    {computedBloomData.total === 0 && (
                      <circle
                        cx="90"
                        cy="90"
                        r="65"
                        fill="none"
                        stroke="#E2E8F0"
                        strokeWidth="18"
                        strokeDasharray="4 4"
                        className="opacity-70"
                      />
                    )}

                    {/* Slices when total > 0 */}
                    {computedBloomData.total > 0 &&
                      donutSlices.map((slice) => {
                        if (slice.count === 0) return null;
                        const isHovered = hoveredLevel === slice.id;
                        return (
                          <circle
                            key={slice.id}
                            cx="90"
                            cy="90"
                            r="65"
                            fill="none"
                            stroke={slice.hex}
                            strokeWidth={isHovered ? 23 : 18}
                            strokeDasharray={slice.dasharray}
                            strokeDashoffset={slice.offset}
                            className="transition-all duration-300 ease-out cursor-pointer hover:opacity-90"
                            onMouseEnter={() => setHoveredLevel(slice.id)}
                            onMouseLeave={() => setHoveredLevel(null)}
                          >
                            <title>{`${slice.nameVi} (${slice.nameEn}): ${slice.count} câu (${slice.percent}%)`}</title>
                          </circle>
                        );
                      })}
                  </svg>

                  {/* Center Content */}
                  <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none text-center px-2">
                    {hoveredItem ? (
                      <>
                        <div
                          className="w-3 h-3 rounded-full mb-1 transition-all"
                          style={{ backgroundColor: hoveredItem.hex }}
                        />
                        <span className="text-xl font-black text-slate-800 leading-none">
                          {hoveredItem.count}
                        </span>
                        <span className="text-[10px] font-bold text-slate-600 truncate max-w-[85px] mt-0.5">
                          {hoveredItem.nameVi}
                        </span>
                        <span
                          className="text-[10px] font-black mt-0.5"
                          style={{ color: hoveredItem.hex }}
                        >
                          {hoveredItem.percent}%
                        </span>
                      </>
                    ) : computedBloomData.total > 0 ? (
                      <>
                        <div className="w-7 h-7 rounded-full bg-purple-50 flex items-center justify-center text-purple-600 mb-0.5">
                          <Brain className="w-4 h-4" />
                        </div>
                        <span className="text-2xl font-black text-slate-800 leading-none tracking-tight">
                          {computedBloomData.total}
                        </span>
                        <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400 mt-1">
                          Câu hỏi
                        </span>
                      </>
                    ) : (
                      <>
                        <GraduationCap className="w-6 h-6 text-slate-300 mb-1" />
                        <span className="text-sm font-bold text-slate-400 leading-none">0 câu</span>
                        <span className="text-[10px] text-slate-400 mt-0.5">Chưa có dữ liệu</span>
                      </>
                    )}
                  </div>
                </div>

                <span className="text-[11px] text-slate-400 mt-2 font-medium text-center">
                  {computedBloomData.total > 0
                    ? 'Rê chuột vào cung biểu đồ để xem chi tiết'
                    : 'Chưa có câu hỏi trong ngân hàng'}
                </span>
              </div>

              {/* Cột phải – Smart Cards (Grid 2 hàng x 2 cột) */}
              <div className="md:col-span-7 grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                {computedBloomData.items.map((item) => {
                  const ItemIcon = item.icon;
                  const isHovered = hoveredLevel === item.id;
                  return (
                    <div
                      key={item.id}
                      onMouseEnter={() => setHoveredLevel(item.id)}
                      onMouseLeave={() => setHoveredLevel(null)}
                      className={`${item.bgClass} border ${item.borderClass} rounded-2xl p-3 sm:p-3.5 transition-all duration-200 cursor-pointer ${
                        isHovered
                          ? 'shadow-sm -translate-y-0.5 ring-2'
                          : 'shadow-2xs hover:shadow-xs'
                      }`}
                      style={{
                        borderColor: isHovered ? item.hex : undefined,
                      }}
                    >
                      {/* Top: Icon + Badge */}
                      <div className="flex items-center justify-between gap-1.5">
                        <div
                          className={`w-7 h-7 rounded-lg ${item.iconBoxClass} flex items-center justify-center shrink-0 shadow-2xs`}
                        >
                          <ItemIcon className="w-3.5 h-3.5" />
                        </div>
                        <span
                          className={`px-2 py-0.5 rounded-full text-[10px] font-black border ${item.badgeClass}`}
                        >
                          {item.percent}%
                        </span>
                      </div>

                      {/* Middle: Title Vi/En + Count */}
                      <div className="mt-2">
                        <div className="flex items-baseline gap-1 truncate">
                          <span className="text-xs font-bold text-slate-800 truncate">
                            {item.nameVi}
                          </span>
                          <span className="text-[10px] text-slate-400 font-semibold truncate">
                            ({item.nameEn})
                          </span>
                        </div>
                        <div className="text-lg sm:text-xl font-black text-slate-800 tracking-tight mt-0.5">
                          {item.count}{' '}
                          <span className="text-[11px] font-semibold text-slate-400">câu</span>
                        </div>
                      </div>

                      {/* Bottom: Mini Progress Bar */}
                      <div className="w-full h-1.5 bg-white/80 rounded-full overflow-hidden mt-2 border border-slate-200/50">
                        <div
                          className="h-full rounded-full transition-all duration-500 ease-out"
                          style={{
                            width: `${item.percent}%`,
                            backgroundColor: item.hex,
                          }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* C. Insight Summary */}
            <div className="mt-4 p-3.5 rounded-2xl bg-gradient-to-r from-teal-50/70 via-sky-50/50 to-slate-50 border border-teal-100/90 flex items-start sm:items-center gap-3 shadow-2xs text-xs">
              <div className="w-8 h-8 rounded-xl bg-[#cbf0ee] text-[#008689] flex items-center justify-center shrink-0 mt-0.5 sm:mt-0 shadow-2xs">
                <Lightbulb className="w-4 h-4" />
              </div>
              <div className="min-w-0 flex-1 text-slate-600 leading-relaxed">
                {computedBloomData.total === 0 ? (
                  <p>
                    <strong className="text-slate-800 font-bold">Chưa có dữ liệu ma trận Bloom:</strong> Ngân hàng đề hiện chưa có câu hỏi nào. Khi bạn tải giáo trình hoặc sinh đề thi AI, hệ thống sẽ tự động phân loại và cập nhật phân bố Bloom theo thời gian thực.
                  </p>
                ) : (
                  <p>
                    <strong className="text-slate-800 font-bold">Nhận xét phân bố thực tế:</strong>{' '}
                    Tổng số {computedBloomData.total} câu hỏi gồm{' '}
                    {computedBloomData.items[0].count} câu Nhận biết ({computedBloomData.items[0].percent}%),{' '}
                    {computedBloomData.items[1].count} câu Thông hiểu ({computedBloomData.items[1].percent}%),{' '}
                    {computedBloomData.items[2].count} câu Vận dụng ({computedBloomData.items[2].percent}%), và{' '}
                    {computedBloomData.items[3].count} câu Phân tích ({computedBloomData.items[3].percent}%).{' '}
                    Tỷ lệ nhóm Cơ bản (Nhận biết & Thông hiểu) là{' '}
                    <span className="font-bold text-slate-800">
                      {computedBloomData.items[0].percent + computedBloomData.items[1].percent}%
                    </span>
                    , nhóm Nâng cao (Vận dụng & Phân tích) là{' '}
                    <span className="font-bold text-slate-800">
                      {computedBloomData.items[2].percent + computedBloomData.items[3].percent}%
                    </span>
                    .
                  </p>
                )}
              </div>
            </div>
          </div>

          <div className="mt-6 pt-4 border-t border-slate-100 flex items-center justify-between text-xs text-slate-500">
            <span>Độ phủ trích dẫn giáo trình</span>
            <span className="font-bold text-[#008689]">100% có nguồn trang</span>
          </div>
        </div>
      </div>
    </div>
  );
};
