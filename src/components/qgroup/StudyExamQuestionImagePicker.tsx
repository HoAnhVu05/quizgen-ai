import React from 'react';
import { Image as ImageIcon, Trash2 } from 'lucide-react';
import { API_BASE } from '../../services/apiClient';
import MathRenderer from '../MathRenderer';

const MATH_DELIMITER_RE = /\$\$?[^$]+\$\$?|\\\(|\\\[/;

function hasMathFormula(text: string): boolean {
  return MATH_DELIMITER_RE.test(text);
}

export const StudyExamMathPreview: React.FC<{
  content?: string;
  compact?: boolean;
  onChange?: (val: string) => void;
  testId?: string;
  className?: string;
}> = ({ content, compact = false, onChange, testId, className = '' }) => {
  const txt = String(content || '');

  if (onChange) {
    const showPreview = hasMathFormula(txt);
    return (
      <div className="w-full min-w-0">
        {compact ? (
          <input
            type="text"
            data-testid={testId}
            value={txt}
            onChange={(e) => onChange(e.target.value)}
            className={`w-full min-w-0 px-2 py-1.5 sm:py-1 rounded-md border border-slate-200 bg-white text-xs text-slate-800 outline-none focus:border-[#008689] ${className}`}
          />
        ) : (
          <textarea
            data-testid={testId}
            rows={2}
            value={txt}
            onChange={(e) => onChange(e.target.value)}
            className={`w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50/70 text-xs font-semibold text-slate-800 outline-none focus:border-[#008689] focus:bg-white resize-y ${className}`}
          />
        )}
        {showPreview && (
          <div className="mt-1 px-2 py-1 rounded-md bg-teal-50/50 border border-teal-100 text-xs text-slate-800 break-words leading-relaxed">
            <MathRenderer content={txt} inline={compact} />
          </div>
        )}
      </div>
    );
  }

  return (
    <div
      className={`rounded-lg border ${
        compact
          ? 'px-2 py-1.5 text-xs bg-white border-slate-200'
          : 'px-2.5 py-2 text-xs font-semibold bg-slate-50/70 border-slate-200 text-slate-800'
      } ${className}`}
    >
      <div className="min-w-0 break-words leading-relaxed">
        {txt.trim() ? <MathRenderer content={txt} inline={compact} /> : <span className="text-slate-400 italic">Trống</span>}
      </div>
    </div>
  );
};

export interface ParsedExamImagePoolItem {
  id: string;
  url: string;
  label: string;
}

interface StudyExamQuestionImagePickerProps {
  imageUrl?: string;
  imagePool: ParsedExamImagePoolItem[];
  onChangeImage: (nextUrl: string) => void;
}

export function resolveExamMediaSrc(rawUrl?: string): string {
  const val = String(rawUrl || '').trim();
  if (!val) return '';
  if (val.startsWith('http://') || val.startsWith('https://') || val.startsWith('data:')) {
    return val;
  }
  const baseOrigin = API_BASE.replace(/\/api\/v1\/?$/, '');
  if (val.startsWith('/api/v1/')) {
    return `${baseOrigin}${val}`;
  }
  return val.startsWith('/') ? `${API_BASE}${val}` : `${API_BASE}/${val}`;
}

export const StudyExamQuestionImagePicker: React.FC<StudyExamQuestionImagePickerProps> = ({
  imageUrl,
  imagePool,
  onChangeImage,
}) => {
  if (!imageUrl && imagePool.length === 0) return null;

  return (
    <div className="space-y-1.5 pt-1">
      {imageUrl && (
        <div className="relative inline-block max-w-full rounded-xl border border-slate-200 bg-slate-50 p-1.5">
          <img
            src={resolveExamMediaSrc(imageUrl)}
            alt="Hình minh họa câu hỏi"
            className="max-h-44 max-w-full object-contain rounded-lg"
          />
          <button
            type="button"
            data-testid="study-history-upload-remove-img-btn"
            onClick={() => onChangeImage('')}
            title="Gỡ hình khỏi câu này"
            className="absolute top-2 right-2 p-1 rounded-lg bg-white/90 hover:bg-rose-50 text-slate-600 hover:text-rose-600 border border-slate-200 shadow-xs cursor-pointer"
          >
            <Trash2 className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {imagePool.length > 0 && (
        <div className="flex items-center gap-1.5">
          <ImageIcon className="w-3.5 h-3.5 text-indigo-600 shrink-0" />
          <select
            data-testid="study-history-upload-img-select"
            value={imageUrl || ''}
            onChange={(e) => onChangeImage(e.target.value)}
            className="flex-1 min-w-0 px-2 py-1 rounded-lg border border-slate-200 bg-slate-50 text-[11px] font-semibold text-slate-700 outline-none focus:border-[#008689]"
          >
            <option value="">-- Không gắn hình minh họa --</option>
            {imagePool.map((item) => (
              <option key={item.id} value={item.url}>
                {item.label}
              </option>
            ))}
          </select>
        </div>
      )}
    </div>
  );
};
