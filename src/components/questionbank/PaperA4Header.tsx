import React from 'react';
import { CustomExamPaperConfig } from '../../types/examPaperConfig';

interface PaperA4HeaderProps {
  universityName: string;
  facultyName: string;
  displayPaperTitle: string;
  subjectName: string;
  examDuration: number;
  examCode: string;
  isEn: boolean;
  customPaperConfig?: CustomExamPaperConfig;
  compact?: boolean;
  pageLabel?: string;
}

export const PaperA4Header: React.FC<PaperA4HeaderProps> = ({
  universityName,
  facultyName,
  displayPaperTitle,
  subjectName,
  examDuration,
  examCode,
  isEn,
  customPaperConfig,
  compact = false,
  pageLabel,
}) => {
  if (compact) {
    return (
      <div className="flex items-center justify-between px-3.5 py-2 rounded-lg border border-slate-300 bg-slate-50/70 text-xs font-bold text-slate-600">
        <span className="truncate">{displayPaperTitle} • {subjectName || (isEn ? 'Subject' : 'Học phần')}</span>
        <span className="shrink-0 text-slate-900">
          {(customPaperConfig?.codeLabel?.trim() || (isEn ? 'TEST CODE:' : 'MÃ ĐỀ:'))} {examCode}
          {pageLabel ? ` — ${pageLabel}` : ''}
        </span>
      </div>
    );
  }

  return (
    <div className="border-2 border-slate-800 p-4 rounded-lg exam-header-box">
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-center border-b border-slate-300 pb-3">
        <div className="space-y-0.5">
          <p className="text-xs font-bold uppercase text-slate-700">
            {universityName || 'TRƯỜNG ĐẠI HỌC GIAO THÔNG VẬN TẢI TP.HCM'}
          </p>
          <p className="text-xs font-extrabold uppercase text-slate-900">
            {facultyName || 'KHOA CÔNG NGHỆ THÔNG TIN'}
          </p>
        </div>
        <div className="space-y-0.5">
          <p className="text-xs font-extrabold uppercase text-slate-900">{displayPaperTitle}</p>
          <p className="text-xs font-semibold text-slate-700">
            {isEn ? 'Subject:' : 'Học phần:'}{' '}
            <span className="font-bold text-slate-900">
              {subjectName || (isEn ? 'Untitled Subject' : 'Chưa đặt tên học phần')}
            </span>
          </p>
          <p className="text-xs text-slate-600">
            {isEn ? (
              <>Time allowed: <strong>{examDuration} minutes</strong> (Excluding distribution time)</>
            ) : (
              <>Thời gian làm bài: <strong>{examDuration} phút</strong> (Không kể thời gian phát đề)</>
            )}
          </p>
        </div>
      </div>

      <div className="pt-3 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-700">
        <div>
          {customPaperConfig?.studentNameLabel?.trim() || (isEn ? 'Student Name:' : 'Họ và tên sinh viên:')}{' '}
          ....................................................{' '}
          {customPaperConfig?.studentIdLabel?.trim() || (isEn ? 'Student ID:' : 'MSSV:')}{' '}
          ........................
        </div>
        <div className="px-3 py-1 border-2 border-slate-900 font-extrabold text-slate-900 uppercase">
          {(customPaperConfig?.codeLabel?.trim() || (isEn ? 'TEST CODE:' : 'MÃ ĐỀ:'))} {examCode}
        </div>
      </div>
    </div>
  );
};
