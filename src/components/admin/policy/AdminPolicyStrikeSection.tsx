import React from 'react';
import { ExtendedUploadPolicy, NumericModerationField } from './useUploadPolicy';

export interface AdminPolicyStrikeSectionProps {
  moderation: ExtendedUploadPolicy['moderation'];
  getDraftValue: (field: NumericModerationField, committedVal: number) => string;
  onDraftChange: (field: NumericModerationField, value: string) => void;
  onCommitField: (field: NumericModerationField, min: number, max: number) => void;
}

export const AdminPolicyStrikeSection: React.FC<AdminPolicyStrikeSectionProps> = ({
  moderation,
  getDraftValue,
  onDraftChange,
  onCommitField,
}) => (
  <>
    <div className="p-4 rounded-2xl bg-amber-50/50 border border-amber-200/80 space-y-3">
      <div className="text-xs font-extrabold text-amber-900">
        Mức cộng điểm Strike 24h theo phân loại vi phạm (tự động cộng khi bị chặn tải lên)
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <div>
          <label htmlFor="admin-policy-strike-low-input" className="block text-[11px] text-slate-700 font-bold mb-1">
            Vi phạm Nhẹ (+Strike / lần)
          </label>
          <input
            id="admin-policy-strike-low-input"
            type="number"
            min={1}
            max={20}
            data-testid="admin-policy-strike-low-input"
            value={getDraftValue('strike_points_low', moderation.strike_points_low ?? 1)}
            onChange={(e) => onDraftChange('strike_points_low', e.target.value)}
            onBlur={() => onCommitField('strike_points_low', 1, 20)}
            className="w-full px-2.5 py-1.5 rounded-lg border border-amber-200 bg-white text-xs font-bold text-slate-900"
          />
          <span className="text-[10px] text-slate-500 mt-0.5 block">Tài liệu lạc đề, rác nhẹ, sai cấu trúc</span>
        </div>
        <div>
          <label htmlFor="admin-policy-strike-high-input" className="block text-[11px] text-slate-700 font-bold mb-1">
            Vi phạm Nặng (+Strike / lần)
          </label>
          <input
            id="admin-policy-strike-high-input"
            type="number"
            min={1}
            max={20}
            data-testid="admin-policy-strike-high-input"
            value={getDraftValue('strike_points_high', moderation.strike_points_high ?? 3)}
            onChange={(e) => onDraftChange('strike_points_high', e.target.value)}
            onBlur={() => onCommitField('strike_points_high', 1, 20)}
            className="w-full px-2.5 py-1.5 rounded-lg border border-amber-200 bg-white text-xs font-bold text-slate-900"
          />
          <span className="text-[10px] text-slate-500 mt-0.5 block">18+/NSFW, spam, né hash lặp lại</span>
        </div>
        <div>
          <label htmlFor="admin-policy-strike-critical-input" className="block text-[11px] text-slate-700 font-bold mb-1">
            Phá hoại hệ thống (+Strike / lần)
          </label>
          <input
            id="admin-policy-strike-critical-input"
            type="number"
            min={1}
            max={20}
            data-testid="admin-policy-strike-critical-input"
            value={getDraftValue('strike_points_critical', moderation.strike_points_critical ?? 5)}
            onChange={(e) => onDraftChange('strike_points_critical', e.target.value)}
            onBlur={() => onCommitField('strike_points_critical', 1, 20)}
            className="w-full px-2.5 py-1.5 rounded-lg border border-amber-200 bg-white text-xs font-bold text-slate-900"
          />
          <span className="text-[10px] text-slate-500 mt-0.5 block">ZIP-bomb, bom trang PDF &gt; trần</span>
        </div>
      </div>
    </div>

    <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-1">
      <div>
        <label htmlFor="admin-policy-cooldown-pts-input" className="block text-[11px] text-slate-600 font-semibold mb-1">
          Điểm phạt Cooldown
        </label>
        <input
          id="admin-policy-cooldown-pts-input"
          type="number"
          min={1}
          max={20}
          data-testid="admin-policy-cooldown-pts-input"
          value={getDraftValue('cooldown_strike_points', moderation.cooldown_strike_points)}
          onChange={(e) => onDraftChange('cooldown_strike_points', e.target.value)}
          onBlur={() => onCommitField('cooldown_strike_points', 1, 20)}
          className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50 text-xs font-bold text-slate-900"
        />
      </div>
      <div>
        <label htmlFor="admin-policy-cooldown-mins-input" className="block text-[11px] text-slate-600 font-semibold mb-1">
          Thời gian Cooldown (phút)
        </label>
        <input
          id="admin-policy-cooldown-mins-input"
          type="number"
          min={1}
          max={1440}
          data-testid="admin-policy-cooldown-mins-input"
          value={getDraftValue('cooldown_minutes', moderation.cooldown_minutes)}
          onChange={(e) => onDraftChange('cooldown_minutes', e.target.value)}
          onBlur={() => onCommitField('cooldown_minutes', 1, 1440)}
          className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50 text-xs font-bold text-slate-900"
        />
      </div>
      <div>
        <label htmlFor="admin-policy-lock-pts-input" className="block text-[11px] text-slate-600 font-semibold mb-1">
          Điểm phạt Khóa TK
        </label>
        <input
          id="admin-policy-lock-pts-input"
          type="number"
          min={2}
          max={30}
          data-testid="admin-policy-lock-pts-input"
          value={getDraftValue('lock_strike_points', moderation.lock_strike_points)}
          onChange={(e) => onDraftChange('lock_strike_points', e.target.value)}
          onBlur={() => onCommitField('lock_strike_points', 2, 30)}
          className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50 text-xs font-bold text-slate-900"
        />
      </div>
      <div>
        <label htmlFor="admin-policy-lock-hrs-input" className="block text-[11px] text-slate-600 font-semibold mb-1">
          Thời gian Khóa TK (giờ)
        </label>
        <input
          id="admin-policy-lock-hrs-input"
          type="number"
          min={1}
          max={720}
          data-testid="admin-policy-lock-hrs-input"
          value={getDraftValue('lock_hours', moderation.lock_hours)}
          onChange={(e) => onDraftChange('lock_hours', e.target.value)}
          onBlur={() => onCommitField('lock_hours', 1, 720)}
          className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50 text-xs font-bold text-slate-900"
        />
      </div>
      <div>
        <label htmlFor="admin-policy-max-pdf-pages-input" className="block text-[11px] text-slate-600 font-semibold mb-1">
          Trần trang PDF
        </label>
        <input
          id="admin-policy-max-pdf-pages-input"
          type="number"
          min={50}
          max={10000}
          data-testid="admin-policy-max-pdf-pages-input"
          value={getDraftValue('max_pdf_pages', moderation.max_pdf_pages)}
          onChange={(e) => onDraftChange('max_pdf_pages', e.target.value)}
          onBlur={() => onCommitField('max_pdf_pages', 50, 10000)}
          className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50 text-xs font-bold text-slate-900"
        />
      </div>
      <div>
        <label htmlFor="admin-policy-max-quarantine-input" className="block text-[11px] text-slate-600 font-semibold mb-1">
          Cách ly tối đa
        </label>
        <input
          id="admin-policy-max-quarantine-input"
          type="number"
          min={1}
          max={100}
          data-testid="admin-policy-max-quarantine-input"
          value={getDraftValue('max_quarantined_files', moderation.max_quarantined_files)}
          onChange={(e) => onDraftChange('max_quarantined_files', e.target.value)}
          onBlur={() => onCommitField('max_quarantined_files', 1, 100)}
          className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50 text-xs font-bold text-slate-900"
        />
      </div>
      <div>
        <label htmlFor="admin-policy-simhash-pct-input" className="block text-[11px] text-slate-600 font-semibold mb-1">
          Ngưỡng SimHash (%)
        </label>
        <input
          id="admin-policy-simhash-pct-input"
          type="number"
          min={50}
          max={99}
          data-testid="admin-policy-simhash-pct-input"
          value={getDraftValue('simhash_threshold_pct', moderation.simhash_threshold_pct)}
          onChange={(e) => onDraftChange('simhash_threshold_pct', e.target.value)}
          onBlur={() => onCommitField('simhash_threshold_pct', 50, 99)}
          className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50 text-xs font-bold text-slate-900"
        />
      </div>
      <div>
        <label htmlFor="admin-policy-shingle-pct-input" className="block text-[11px] text-slate-600 font-semibold mb-1">
          Ngưỡng Shingle (%)
        </label>
        <input
          id="admin-policy-shingle-pct-input"
          type="number"
          min={50}
          max={99}
          data-testid="admin-policy-shingle-pct-input"
          value={getDraftValue('shingle_threshold_pct', moderation.shingle_threshold_pct)}
          onChange={(e) => onDraftChange('shingle_threshold_pct', e.target.value)}
          onBlur={() => onCommitField('shingle_threshold_pct', 50, 99)}
          className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50 text-xs font-bold text-slate-900"
        />
      </div>
    </div>
  </>
);
