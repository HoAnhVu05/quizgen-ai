import React from 'react';
import { ChevronDown, FileCheck, School, Upload } from 'lucide-react';
import {
  ACADEMIC_TITLES,
  getFacultiesForUniversity,
  VIETNAMESE_UNIVERSITIES,
} from '../../data/academicInstitutions';
import { RegisterForm } from './registerHelpers';

type UniversityOption = (typeof VIETNAMESE_UNIVERSITIES)[number];

export interface RegisterInstitutionFieldsProps {
  form: RegisterForm;
  setField: (field: keyof RegisterForm, value: any) => void;
  isUnivDropdownOpen: boolean;
  setIsUnivDropdownOpen: React.Dispatch<React.SetStateAction<boolean>>;
  isCustomFaculty: boolean;
  setIsCustomFaculty: (v: boolean) => void;
  customFacultyText: string;
  setCustomFacultyText: (v: string) => void;
  univDropdownRef: React.RefObject<HTMLDivElement>;
  filteredUniversities: UniversityOption[];
  currentFaculties: string[];
  proofInputRef: React.RefObject<HTMLInputElement>;
  proofFileName: string;
  proofNote: string;
  setProofNote: (v: string) => void;
  onProofFileChange: (e: React.ChangeEvent<HTMLInputElement>) => void;
}

export const RegisterInstitutionFields: React.FC<RegisterInstitutionFieldsProps> = ({
  form,
  setField,
  isUnivDropdownOpen,
  setIsUnivDropdownOpen,
  isCustomFaculty,
  setIsCustomFaculty,
  customFacultyText,
  setCustomFacultyText,
  univDropdownRef,
  filteredUniversities,
  currentFaculties,
  proofInputRef,
  proofFileName,
  proofNote,
  setProofNote,
  onProofFileChange,
}) => (
  <div className="p-3.5 rounded-xl bg-amber-50/70 border border-amber-200 space-y-2.5">
    <div className="flex items-start gap-2 text-amber-900">
      <FileCheck className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
      <div className="text-xs">
        <p className="font-bold">Thông tin đơn vị &amp; Minh chứng Giảng viên</p>
        <p className="text-[11px] text-amber-800 mt-0.5">
          Quanta AI sẽ tự động đọc và phê duyệt ngay nếu minh chứng hợp lệ, hoặc chuyển Ban Quản Trị duyệt.
        </p>
      </div>
    </div>

    <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
      <select
        data-testid="register-academic-title-select"
        value={form.academicTitle}
        onChange={(e) => setField('academicTitle', e.target.value)}
        className="w-full bg-white border border-amber-200 rounded-xl px-2.5 py-2 text-xs text-slate-900 outline-none focus:border-[#008689]"
      >
        {ACADEMIC_TITLES.map((t) => (
          <option key={t.value} value={t.value}>
            {t.label}
          </option>
        ))}
      </select>

      <div className="sm:col-span-2 relative" ref={univDropdownRef}>
        <div className="relative">
          <School className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 z-10" />
          <input
            data-testid="register-university-input"
            name="university"
            type="text"
            autoComplete="organization"
            value={form.university}
            onFocus={() => setIsUnivDropdownOpen(true)}
            onChange={(e) => {
              const val = e.target.value;
              setField('university', val);
              setIsUnivDropdownOpen(true);
              const newFaculties = getFacultiesForUniversity(val);
              if (!newFaculties.includes(form.faculty)) {
                setField('faculty', newFaculties[0] || 'Khoa Công nghệ Thông tin');
              }
            }}
            placeholder="Trường đại học / Đơn vị..."
            className="w-full bg-white border border-amber-200 rounded-xl pl-8 pr-7 py-2 text-xs text-slate-900 outline-none focus:border-[#008689]"
          />
          <button
            type="button"
            data-testid="register-univ-dropdown-btn"
            onClick={() => setIsUnivDropdownOpen((prev) => !prev)}
            className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 p-0.5 cursor-pointer"
          >
            <ChevronDown className="w-3.5 h-3.5" />
          </button>
        </div>
        {isUnivDropdownOpen && (
          <div className="absolute left-0 right-0 top-full mt-1 bg-white border border-slate-200 rounded-xl shadow-xl max-h-44 overflow-y-auto z-50 py-1 divide-y divide-slate-50">
            {filteredUniversities.map((u, uIdx) => (
              <button
                key={u.id}
                type="button"
                data-testid={`register-univ-opt-btn-${u.id || uIdx}`}
                onClick={() => {
                  setField('university', u.name);
                  setIsUnivDropdownOpen(false);
                  setField('faculty', u.faculties[0] || 'Khoa Công nghệ Thông tin');
                  setIsCustomFaculty(false);
                }}
                className="w-full px-3 py-1.5 text-left text-xs hover:bg-teal-50 flex items-center justify-between cursor-pointer"
              >
                <span className="truncate font-semibold text-slate-800">{u.name}</span>
                <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-slate-100 text-slate-600 shrink-0">
                  {u.shortName}
                </span>
              </button>
            ))}
          </div>
        )}
      </div>
    </div>

    <div className="flex items-center justify-between gap-2">
      {isCustomFaculty ? (
        <input
          data-testid="register-custom-faculty-input"
          type="text"
          value={customFacultyText}
          onChange={(e) => {
            setCustomFacultyText(e.target.value);
            setField('faculty', e.target.value);
          }}
          placeholder="Nhập tên Khoa / Viện / Bộ môn..."
          className="flex-1 bg-white border border-amber-200 rounded-xl px-3 py-2 text-xs text-slate-900 outline-none focus:border-[#008689]"
        />
      ) : (
        <select
          data-testid="register-faculty-select"
          value={form.faculty}
          onChange={(e) => {
            const val = e.target.value;
            if (val === '__custom__') {
              setIsCustomFaculty(true);
              setCustomFacultyText('');
            } else {
              setField('faculty', val);
            }
          }}
          className="flex-1 bg-white border border-amber-200 rounded-xl px-3 py-2 text-xs text-slate-900 outline-none focus:border-[#008689]"
        >
          {!form.faculty && <option value="">-- Chọn Khoa / Đơn vị --</option>}
          {currentFaculties.map((f) => (
            <option key={f} value={f}>{f}</option>
          ))}
          <option value="__custom__">+ Nhập Khoa / Đơn vị khác...</option>
        </select>
      )}
      <button
        type="button"
        data-testid="register-custom-faculty-toggle-btn"
        onClick={() => setIsCustomFaculty(!isCustomFaculty)}
        className="text-[11px] text-[#008689] font-bold hover:underline shrink-0 cursor-pointer"
      >
        {isCustomFaculty ? 'Chọn DS' : '+ Nhập khác'}
      </button>
    </div>

    <input
      ref={proofInputRef}
      data-testid="register-proof-file-input"
      type="file"
      accept="image/png,image/jpeg,image/webp,application/pdf"
      className="hidden"
      onChange={onProofFileChange}
    />
    <button
      type="button"
      data-testid="register-proof-upload-btn"
      onClick={() => proofInputRef.current?.click()}
      className="w-full flex items-center justify-center gap-2 py-2 px-3 rounded-xl bg-white hover:bg-amber-50 border border-dashed border-amber-400 text-xs font-bold text-amber-900 transition-colors cursor-pointer"
    >
      <Upload className="w-3.5 h-3.5" />
      <span>{proofFileName ? `Đã chọn: ${proofFileName}` : 'Chọn ảnh / PDF minh chứng Giảng viên'}</span>
    </button>

    <textarea
      data-testid="register-proof-note-textarea"
      rows={2}
      value={proofNote}
      onChange={(e) => setProofNote(e.target.value)}
      placeholder="Ghi chú xác minh (VD: Mã cán bộ, Email trường, Bộ môn giảng dạy...)"
      className="w-full px-3 py-2 rounded-xl border border-amber-200 bg-white text-xs text-slate-800 outline-none focus:border-[#008689]"
    />
  </div>
);
