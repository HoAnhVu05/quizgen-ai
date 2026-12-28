import React, { useState } from 'react';
import { Plus, X } from 'lucide-react';

interface QuantaAddReleaseModalProps {
  open: boolean;
  onClose: () => void;
  onSave: (payload: { version: string; title: string; summary: string; fixedIssues: string[] }) => Promise<void>;
}

export const QuantaAddReleaseModal: React.FC<QuantaAddReleaseModalProps> = ({
  open,
  onClose,
  onSave,
}) => {
  const [ver, setVer] = useState('');
  const [title, setTitle] = useState('');
  const [summary, setSummary] = useState('');
  const [saving, setSaving] = useState(false);

  if (!open) return null;

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ver.trim() || !title.trim()) return;
    setSaving(true);
    try {
      await onSave({
        version: ver.trim(),
        title: title.trim(),
        summary: summary.trim(),
        fixedIssues: summary.trim() ? [summary.trim()] : [],
      });
      setVer('');
      setTitle('');
      setSummary('');
      onClose();
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 bg-slate-900/40 backdrop-blur-[1px] flex items-center justify-center p-4"
      onClick={onClose}
    >
      <form
        data-testid="admin-obs-evo-add-modal"
        onSubmit={(e) => void handleSave(e)}
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-md bg-white rounded-2xl border border-slate-200 shadow-2xl overflow-hidden"
      >
        <div className="px-5 py-3.5 border-b border-slate-100 flex items-center justify-between">
          <h3 className="text-sm font-extrabold text-slate-900">Ghi nhận mốc phiên bản mới</h3>
          <button
            type="button"
            data-testid="admin-obs-evo-modal-close-btn"
            onClick={onClose}
            className="p-1 rounded-lg text-slate-400 hover:bg-slate-100 cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
        <div className="p-5 space-y-3 text-xs">
          <div className="space-y-1">
            <label className="font-semibold text-slate-600">Phiên bản</label>
            <input
              type="text"
              data-testid="admin-obs-evo-version-input"
              value={ver}
              onChange={(e) => setVer(e.target.value)}
              placeholder="Ví dụ: v3.5"
              className="w-full px-3 py-2 border border-slate-200 rounded-xl focus:outline-none focus:border-[#008689]"
            />
          </div>
          <div className="space-y-1">
            <label className="font-semibold text-slate-600">Tiêu đề ngắn</label>
            <input
              type="text"
              data-testid="admin-obs-evo-title-input"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Mô tả trọng tâm đợt nâng cấp..."
              className="w-full px-3 py-2 border border-slate-200 rounded-xl focus:outline-none focus:border-[#008689]"
            />
          </div>
          <div className="space-y-1">
            <label className="font-semibold text-slate-600">Tóm tắt thay đổi</label>
            <textarea
              rows={3}
              data-testid="admin-obs-evo-summary-input"
              value={summary}
              onChange={(e) => setSummary(e.target.value)}
              placeholder="Ghi ngắn gọn các cải tiến chính..."
              className="w-full px-3 py-2 border border-slate-200 rounded-xl focus:outline-none focus:border-[#008689]"
            />
          </div>
        </div>
        <div className="px-5 py-3 border-t border-slate-100 bg-slate-50/70 flex justify-end gap-2">
          <button
            type="submit"
            disabled={saving || !ver.trim() || !title.trim()}
            data-testid="admin-obs-evo-save-btn"
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#008689] hover:bg-[#007073] disabled:opacity-50 text-white text-xs font-bold cursor-pointer"
          >
            <Plus className="w-3.5 h-3.5" />
            {saving ? 'Đang lưu...' : 'Lưu mốc'}
          </button>
        </div>
      </form>
    </div>
  );
};
