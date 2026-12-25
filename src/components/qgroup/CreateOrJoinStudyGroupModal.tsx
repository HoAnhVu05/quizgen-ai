import React, { useEffect, useState } from 'react';
import { BookOpen, Check, Hash, Info, Loader2, Plus, Search, Users, X } from 'lucide-react';
import { apiClient, API_BASE } from '../../services/apiClient';
import type { UserProfile } from '../../types';
import type { StudyGroupSummary } from './studyGroupTypes';

interface CreateOrJoinStudyGroupModalProps {
  isOpen: boolean;
  onClose: () => void;
  currentUser: UserProfile;
  isStudent?: boolean;
  publicGroups?: StudyGroupSummary[];
  initialTab?: 'create' | 'join_co';
  onSuccess?: (group: StudyGroupSummary, meta?: { membershipStatus?: string; isJoin?: boolean }) => void;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export const CreateOrJoinStudyGroupModal: React.FC<CreateOrJoinStudyGroupModalProps> = ({
  isOpen,
  onClose,
  currentUser,
  isStudent = false,
  publicGroups = [],
  initialTab = 'create',
  onSuccess,
  onShowToast,
}) => {
  const [tab, setTab] = useState<'create' | 'join_co'>(initialTab);
  const [name, setName] = useState('');
  const [subject, setSubject] = useState('');
  const [semester, setSemester] = useState('HK1 2026-2027');
  const [joinPolicy, setJoinPolicy] = useState<'auto' | 'approval' | 'closed'>('auto');
  const [isPublic, setIsPublic] = useState(false);
  const [description, setDescription] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const [joinCode, setJoinCode] = useState('');
  const [joining, setJoining] = useState(false);

  useEffect(() => {
    if (isOpen) {
      setTab(initialTab);
    }
  }, [isOpen, initialTab]);

  if (!isOpen) return null;

  const extractJoinCode = (rawInput: string) => {
    let raw = rawInput.trim();
    if (/^https?:\/\//i.test(raw)) {
      try {
        const parsed = new URL(raw);
        for (const [k, v] of parsed.searchParams.entries()) {
          if (k.toLowerCase() === 'joinstudygroup' || k.toLowerCase() === 'joingroup') {
            raw = v;
            break;
          }
        }
      } catch {}
    }
    return raw.replace(/^#+/, '').trim().toUpperCase();
  };

  const handleCreateGroup = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim() || submitting) return;
    setSubmitting(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/student/groups`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          lecturer_id: currentUser.id,
          lecturer_email: currentUser.email,
          lecturer_name: currentUser.fullName,
          name: name.trim(),
          subject: subject.trim() || 'Chung',
          semester: semester.trim() || 'HK1 2026-2027',
          description: description.trim(),
          join_policy: joinPolicy,
          is_public: isPublic,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok && data?.group) {
        setName('');
        setSubject('');
        setDescription('');
        setIsPublic(false);
        setJoinPolicy('auto');
        window.dispatchEvent(
          new CustomEvent('quanta:study-groups-sync', {
            detail: { action: 'create', group: data.group },
          })
        );
        onSuccess?.(data.group);
        onShowToast?.('success', 'Đã tạo lớp học tập', `Mã lớp: ${data.group.joinCode || ''}`);
        onClose();
      } else {
        onShowToast?.('error', 'Không thể tạo lớp', data?.detail || 'Vui lòng thử lại.');
      }
    } catch {
      onShowToast?.('error', 'Lỗi kết nối', 'Không thể tạo lớp học tập.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleJoinCoLecturer = async () => {
    const code = extractJoinCode(joinCode);
    if (!code || joining) return;
    setJoining(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/student/groups/join-as-lecturer`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          join_code: code,
          lecturer_id: currentUser.id,
          lecturer_email: currentUser.email,
          lecturer_name: currentUser.fullName,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok && data?.group) {
        setJoinCode('');
        window.dispatchEvent(
          new CustomEvent('quanta:study-groups-sync', {
            detail: { action: 'join_as_lecturer', group: data.group },
          })
        );
        onSuccess?.(data.group, { isJoin: true });
        onShowToast?.('success', 'Tham gia đồng giảng dạy', data?.message || 'Đã vào lớp với quyền Giảng viên.');
        onClose();
      } else {
        onShowToast?.('warning', 'Không thể tham gia lớp', data?.detail || 'Mã lớp không hợp lệ.');
      }
    } catch {
      onShowToast?.('error', 'Lỗi kết nối', 'Không thể tham gia đồng giảng dạy.');
    } finally {
      setJoining(false);
    }
  };

  const handleStudentJoin = async (overrideCode?: string) => {
    const code = extractJoinCode(overrideCode ?? joinCode);
    if (!code || joining) return;
    setJoining(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/student/groups/join`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          join_code: code,
          student_id: currentUser.id,
          student_email: currentUser.email,
          student_name: currentUser.fullName,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok && data?.group) {
        if (!overrideCode) setJoinCode('');
        window.dispatchEvent(
          new CustomEvent('quanta:study-groups-sync', {
            detail: { action: 'join_group', group: data.group, membershipStatus: data.membershipStatus },
          })
        );
        onSuccess?.(data.group, { membershipStatus: data.membershipStatus, isJoin: true });
        onShowToast?.('success', 'Tham gia lớp thành công', data?.message || `Đã vào lớp ${data.group.name}!`);
        onClose();
      } else {
        onShowToast?.('warning', 'Không thể vào lớp', data?.detail || 'Mã lớp không hợp lệ.');
      }
    } catch {
      onShowToast?.('error', 'Lỗi kết nối', 'Không thể gửi yêu cầu vào lớp.');
    } finally {
      setJoining(false);
    }
  };

  return (
    <div
      data-testid="qgroup-study-modal"
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/40 backdrop-blur-xs animate-fade-in"
      onClick={onClose}
    >
      <div
        className="bg-white rounded-2xl shadow-2xl max-w-xl sm:max-w-xl lg:max-w-2xl w-full border border-slate-200 overflow-hidden flex flex-col animate-scale-up"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="px-5 py-4 border-b border-slate-100 flex items-center justify-between">
          <div>
            <h3 className="font-bold text-base text-slate-900 flex items-center gap-1.5">
              <BookOpen className="w-4 h-4 text-[#008689]" />
              <span>{isStudent ? 'Tham gia Kênh Học Tập HS/SV' : 'Kênh Học Tập & Thi Thử HS/SV'}</span>
            </h3>
            <p className="text-xs text-slate-400 mt-0.5">
              {isStudent
                ? 'Nhập mã lớp 6 ký tự hoặc chọn lớp công khai để thảo luận, ôn tập & thi thử cùng Giảng viên'
                : 'Tạo lớp học tập cấp mã cho HS/SV, giao đề hẹn giờ và thảo luận trực tiếp ngay trong Q-Group'}
            </p>
          </div>
          <button
            data-testid="qgroup-study-modal-close-btn"
            type="button"
            onClick={onClose}
            className="p-1 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100 transition-colors cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {!isStudent && (
          <div className="px-5 pt-3">
            <div className="flex items-center gap-1 p-1 bg-slate-100 rounded-lg select-none">
              <button
                data-testid="qgroup-study-tab-create-btn"
                type="button"
                onClick={() => setTab('create')}
                className={`flex-1 py-1.5 rounded-md text-xs font-semibold transition-all flex items-center justify-center gap-1.5 cursor-pointer ${
                  tab === 'create'
                    ? 'bg-white text-slate-900 shadow-2xs font-bold'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                <Plus className="w-3.5 h-3.5" />
                <span>Tạo lớp học tập mới</span>
              </button>
              <button
                data-testid="qgroup-study-tab-join-co-btn"
                type="button"
                onClick={() => setTab('join_co')}
                className={`flex-1 py-1.5 rounded-md text-xs font-semibold transition-all flex items-center justify-center gap-1.5 cursor-pointer ${
                  tab === 'join_co'
                    ? 'bg-white text-slate-900 shadow-2xs font-bold'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                <Hash className="w-3.5 h-3.5" />
                <span>Nhập mã đồng giảng dạy</span>
              </button>
            </div>
          </div>
        )}

        <form
          id="qgroup-study-modal-form"
          onSubmit={(e) => {
            if (isStudent) {
              e.preventDefault();
              void handleStudentJoin();
            } else if (tab === 'create') {
              void handleCreateGroup(e);
            } else {
              e.preventDefault();
              void handleJoinCoLecturer();
            }
          }}
          className="p-5 space-y-3.5 max-h-[70vh] overflow-y-auto text-xs"
        >
          {isStudent ? (
            <>
              <div className="p-3.5 bg-slate-50 border border-slate-200 rounded-xl space-y-1.5">
                <span className="font-semibold text-slate-800 text-[11px] flex items-center gap-1.5">
                  <Info className="w-3.5 h-3.5 text-[#008689]" />
                  <span>Tham gia lớp bằng Mã mời</span>
                </span>
                <p className="text-slate-600 text-[11px] leading-relaxed">
                  Nhập mã lớp 6 ký tự (VD: <strong className="font-mono text-slate-800">9X79NP</strong>) hoặc dán đường link mời từ Giảng viên.
                </p>
              </div>

              <div>
                <label className="font-semibold text-slate-700">Mã lớp học tập hoặc Link mời *</label>
                <div className="relative mt-1">
                  <Hash className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-slate-500" />
                  <input
                    data-testid="qgroup-study-student-code-input"
                    type="text"
                    value={joinCode}
                    onChange={(e) => {
                      const val = e.target.value;
                      setJoinCode(/^https?:\/\//i.test(val.trim()) ? val : val.toUpperCase());
                    }}
                    placeholder="VD: 9X79NP hoặc https://..."
                    className="w-full pl-9 pr-3 py-2.5 bg-slate-50 border border-slate-300 rounded-xl outline-none focus:border-[#008689] focus:bg-white font-mono font-bold text-slate-800 placeholder-slate-400 text-xs tracking-wider"
                    autoFocus
                  />
                </div>
              </div>

              <div className="pt-1 text-[11px] text-slate-500">
                Để bảo vệ quyền riêng tư, vui lòng nhập chính xác mã lớp học tập do giảng viên cung cấp.
              </div>
            </>
          ) : tab === 'create' ? (
            <>
              <div>
                <label className="font-semibold text-slate-700">Tên lớp học tập *</label>
                <input
                  data-testid="qgroup-study-create-name-input"
                  required
                  type="text"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="VD: Cấu trúc Dữ liệu & Giải thuật - K24A"
                  className="w-full mt-1 px-3 py-2 bg-slate-50 border border-slate-300 rounded-xl outline-none focus:border-[#008689] focus:bg-white transition-all text-xs text-slate-800"
                  autoFocus
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="font-semibold text-slate-700">Môn học / Học phần</label>
                  <input
                    data-testid="qgroup-study-create-subject-input"
                    type="text"
                    value={subject}
                    onChange={(e) => setSubject(e.target.value)}
                    placeholder="VD: Công nghệ Phần mềm"
                    className="w-full mt-1 px-3 py-2 bg-slate-50 border border-slate-300 rounded-xl outline-none focus:border-[#008689] focus:bg-white transition-all text-xs text-slate-800"
                  />
                </div>
                <div>
                  <label className="font-semibold text-slate-700">Học kỳ</label>
                  <input
                    data-testid="qgroup-study-create-semester-input"
                    type="text"
                    value={semester}
                    onChange={(e) => setSemester(e.target.value)}
                    placeholder="VD: HK1 2026-2027"
                    className="w-full mt-1 px-3 py-2 bg-slate-50 border border-slate-300 rounded-xl outline-none focus:border-[#008689] focus:bg-white transition-all text-xs text-slate-800"
                  />
                </div>
              </div>

              <div>
                <label className="font-semibold text-slate-700">Chế độ tham gia của Học sinh / Sinh viên</label>
                <select
                  data-testid="qgroup-study-create-policy-select"
                  value={joinPolicy}
                  onChange={(e) => setJoinPolicy(e.target.value as 'auto' | 'approval' | 'closed')}
                  className="w-full mt-1 px-3 py-2 bg-slate-50 border border-slate-300 rounded-xl outline-none focus:border-[#008689] focus:bg-white text-xs text-slate-800 font-medium cursor-pointer"
                >
                  <option value="auto">Sinh viên nhập mã vào thẳng lớp (Tự động duyệt)</option>
                  <option value="approval">Sinh viên xin vào, Giảng viên duyệt thủ công</option>
                  <option value="closed">Tạm khóa nhận thêm sinh viên</option>
                </select>
              </div>

              <div>
                <label className="font-semibold text-slate-700">Mô tả lớp học</label>
                <textarea
                  data-testid="qgroup-study-create-desc-textarea"
                  rows={2}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="Nội dung ôn tập, quy định làm bài thi thử, lịch học..."
                  className="w-full mt-1 px-3 py-2 bg-slate-50 border border-slate-300 rounded-xl outline-none focus:border-[#008689] focus:bg-white transition-all text-xs text-slate-800 resize-none"
                />
              </div>

              <label className="flex items-center gap-2.5 p-3 rounded-xl bg-slate-50 border border-slate-200 cursor-pointer hover:bg-teal-50/40 transition-colors">
                <input
                  data-testid="qgroup-study-create-public-checkbox"
                  type="checkbox"
                  checked={isPublic}
                  onChange={(e) => setIsPublic(e.target.checked)}
                  className="rounded border-slate-300 text-[#008689] focus:ring-[#008689]"
                />
                <span className="text-xs text-slate-700 font-medium">
                  Hiển thị trong danh sách lớp công khai để HS/SV tìm kiếm và xin tham gia
                </span>
              </label>
            </>
          ) : (
            <div className="space-y-3.5">
              <div className="p-3.5 bg-slate-50 border border-slate-200 rounded-xl space-y-1.5">
                <span className="font-semibold text-slate-800 text-[11px] flex items-center gap-1.5">
                  <Info className="w-3.5 h-3.5 text-[#008689]" />
                  <span>Đồng giảng dạy cùng Giảng viên khác</span>
                </span>
                <p className="text-slate-600 text-[11px] leading-relaxed">
                  Nhập mã lớp 6 ký tự (VD: <strong className="font-mono text-slate-800">9X79NP</strong>) hoặc dán link mời để tham gia lớp học tập với quyền Đồng Giảng Viên (giao bài, chấm điểm, duyệt SV).
                </p>
              </div>

              <div>
                <label className="font-semibold text-slate-700">Mã lớp học tập hoặc Link mời *</label>
                <div className="relative mt-1">
                  <Hash className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-slate-500" />
                  <input
                    data-testid="qgroup-study-join-co-code-input"
                    type="text"
                    value={joinCode}
                    onChange={(e) => {
                      const val = e.target.value;
                      setJoinCode(/^https?:\/\//i.test(val.trim()) ? val : val.toUpperCase());
                    }}
                    placeholder="VD: 9X79NP hoặc https://..."
                    className="w-full pl-9 pr-3 py-2.5 bg-slate-50 border border-slate-300 rounded-xl outline-none focus:border-[#008689] focus:bg-white font-mono font-bold text-slate-800 placeholder-slate-400 text-xs tracking-wider"
                    autoFocus
                  />
                </div>
              </div>
            </div>
          )}
        </form>

        <div className="px-5 py-3 bg-slate-50 border-t border-slate-100 flex items-center justify-end gap-2 text-xs">
          <button
            data-testid="qgroup-study-modal-cancel-btn"
            type="button"
            onClick={onClose}
            className="px-4 py-2 rounded-lg bg-white border border-slate-200 hover:bg-slate-100 text-slate-700 font-semibold cursor-pointer transition-colors"
          >
            Hủy
          </button>
          {isStudent ? (
            <button
              data-testid="qgroup-study-student-join-submit-btn"
              type="submit"
              form="qgroup-study-modal-form"
              disabled={!joinCode.trim() || joining}
              className="px-5 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 disabled:opacity-40 text-white font-semibold text-xs shadow-xs cursor-pointer flex items-center gap-1.5 transition-colors"
            >
              {joining ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Check className="w-3.5 h-3.5" />}
              <span>{joining ? 'Đang vào lớp...' : 'Tham gia lớp ngay'}</span>
            </button>
          ) : tab === 'create' ? (
            <button
              data-testid="qgroup-study-create-submit-btn"
              type="submit"
              form="qgroup-study-modal-form"
              disabled={!name.trim() || submitting}
              className="px-5 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 disabled:opacity-40 text-white font-semibold text-xs shadow-xs cursor-pointer flex items-center gap-1.5 transition-colors"
            >
              {submitting ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Check className="w-3.5 h-3.5" />}
              <span>{submitting ? 'Đang tạo lớp...' : 'Tạo lớp học tập'}</span>
            </button>
          ) : (
            <button
              data-testid="qgroup-study-join-co-submit-btn"
              type="submit"
              form="qgroup-study-modal-form"
              disabled={!joinCode.trim() || joining}
              className="px-5 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 disabled:opacity-40 text-white font-semibold text-xs shadow-xs cursor-pointer flex items-center gap-1.5 transition-colors"
            >
              {joining ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Check className="w-3.5 h-3.5" />}
              <span>{joining ? 'Đang tham gia...' : 'Tham gia đồng giảng dạy'}</span>
            </button>
          )}
        </div>
      </div>
    </div>
  );
};
