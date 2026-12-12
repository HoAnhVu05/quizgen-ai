import React, { useState } from 'react';
import { BookOpen, Loader2, Plus, Search, Users, X } from 'lucide-react';
import type { StudentStudyGroupRaw } from './studentQGroupHelpers';

interface StudentJoinClassModalProps {
  isOpen: boolean;
  publicGroups: StudentStudyGroupRaw[];
  joining: boolean;
  onClose: () => void;
  onJoinByCode: (code: string) => Promise<void>;
}

export const StudentJoinClassModal: React.FC<StudentJoinClassModalProps> = ({
  isOpen,
  publicGroups,
  joining,
  onClose,
  onJoinByCode,
}) => {
  const [joinInput, setJoinInput] = useState('');

  if (!isOpen) return null;

  const submitJoin = async (overrideCode?: string) => {
    const val = (overrideCode ?? joinInput).trim();
    if (!val || joining) return;
    await onJoinByCode(val);
    if (!overrideCode) setJoinInput('');
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/40 backdrop-blur-xs animate-fade-in"
      onClick={onClose}
    >
      <div
        className="bg-white rounded-2xl shadow-2xl max-w-lg w-full border border-slate-200 overflow-hidden flex flex-col max-h-[85vh]"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="px-5 py-4 border-b border-slate-100 flex items-center justify-between">
          <div>
            <h3 className="font-bold text-base text-slate-900 flex items-center gap-2">
              <BookOpen className="w-4 h-4 text-[#008689]" />
              <span>Tham gia Kênh học tập mới</span>
            </h3>
            <p className="text-xs text-slate-500 mt-0.5">
              Nhập mã lớp 6 ký tự (hoặc dán link mời từ Giảng viên) để tham gia làm bài ôn tập &amp; thi thử
            </p>
          </div>
          <button
            type="button"
            data-testid="student-join-class-close-btn"
            onClick={onClose}
            className="p-1 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100 cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-5 space-y-4 overflow-y-auto">
          <div className="space-y-2">
            <label className="text-xs font-bold text-slate-700 block">Mã lớp hoặc Link mời</label>
            <div className="flex gap-2">
              <input
                type="text"
                data-testid="student-join-class-code-input"
                value={joinInput}
                onChange={(e) => setJoinInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') void submitJoin();
                }}
                placeholder="VD: 9X79NP hoặc https://..."
                className="flex-1 px-3.5 py-2 rounded-xl border border-slate-200 text-xs font-mono outline-none focus:border-[#008689]"
              />
              <button
                type="button"
                data-testid="student-join-class-submit-btn"
                disabled={joining || !joinInput.trim()}
                onClick={() => void submitJoin()}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#008689] hover:bg-[#007375] text-white text-xs font-bold cursor-pointer disabled:opacity-50"
              >
                {joining ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Plus className="w-3.5 h-3.5" />}
                <span>Vào lớp</span>
              </button>
            </div>
          </div>

          <div className="pt-2 border-t border-slate-100 space-y-2">
            <div className="flex items-center gap-1.5 text-xs font-bold text-slate-700">
              <Search className="w-3.5 h-3.5 text-[#008689]" />
              <span>Các lớp học phần đang mở công khai ({publicGroups.length})</span>
            </div>
            {publicGroups.length === 0 ? (
              <p className="text-xs text-slate-400 italic py-4 text-center">
                Hiện chưa có lớp công khai nào khác để tham gia.
              </p>
            ) : (
              <div className="space-y-2 max-h-60 overflow-y-auto pr-1">
                {publicGroups.map((pg) => (
                  <div
                    key={pg.id}
                    className="p-3 rounded-xl bg-slate-50 border border-slate-200 flex items-center justify-between gap-3"
                  >
                    <div className="min-w-0">
                      <div className="text-xs font-extrabold text-slate-900 truncate">{pg.name}</div>
                      <div className="text-[11px] text-slate-500 truncate mt-0.5 flex items-center gap-1.5">
                        <span>{pg.subject || 'Học phần'}</span>
                        <span>·</span>
                        <span>GV: {pg.lecturerName || 'Giảng viên'}</span>
                        <span>·</span>
                        <span className="inline-flex items-center gap-0.5">
                          <Users className="w-3 h-3" />
                          {pg.memberCount || 0}
                        </span>
                      </div>
                    </div>
                    {pg.myStatus === 'approved' ? (
                      <span className="px-2.5 py-1 rounded-lg bg-emerald-100 text-emerald-700 text-[11px] font-bold shrink-0">
                        Đã tham gia
                      </span>
                    ) : pg.myStatus === 'pending' ? (
                      <span className="px-2.5 py-1 rounded-lg bg-amber-100 text-amber-800 text-[11px] font-bold shrink-0">
                        Chờ duyệt
                      </span>
                    ) : (
                      <button
                        type="button"
                        data-testid="student-join-class-public-btn"
                        disabled={joining}
                        onClick={() => void submitJoin(pg.joinCode || pg.id)}
                        className="px-3 py-1.5 rounded-lg bg-[#008689] hover:bg-[#007375] text-white text-[11px] font-bold shrink-0 cursor-pointer disabled:opacity-50"
                      >
                        Tham gia
                      </button>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
