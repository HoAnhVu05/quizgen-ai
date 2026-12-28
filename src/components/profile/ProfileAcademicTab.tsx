import React from 'react';
import { Building2, MapPin } from 'lucide-react';

export interface ProfileAcademicTabProps {
  isStudent: boolean;
  draftUniversity: string;
  setDraftUniversity: (v: string) => void;
  draftOffice: string;
  setDraftOffice: (v: string) => void;
  draftFaculty: string;
  setDraftFaculty: (v: string) => void;
  draftDept: string;
  setDraftDept: (v: string) => void;
  draftSubjects: string;
  setDraftSubjects: (v: string) => void;
  draftResearch: string;
  setDraftResearch: (v: string) => void;
}

export const ProfileAcademicTab: React.FC<ProfileAcademicTabProps> = ({
  isStudent,
  draftUniversity,
  setDraftUniversity,
  draftOffice,
  setDraftOffice,
  draftFaculty,
  setDraftFaculty,
  draftDept,
  setDraftDept,
  draftSubjects,
  setDraftSubjects,
  draftResearch,
  setDraftResearch,
}) => (
  <div className="space-y-4">
    {/* University & Office */}
    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
      <div>
        <label className="block text-xs font-bold text-slate-700 uppercase tracking-wider mb-1.5">
          {isStudent ? '1. Trường Đại học / THPT' : '1. Trường Đại học / Học viện'}
        </label>
        <div className="relative flex items-center">
          <Building2 className="w-4 h-4 text-slate-400 absolute left-3.5" />
          <input
            data-testid="profile-univ-input"
            type="text"
            list="profile-univ-list"
            value={draftUniversity}
            onChange={(e) => setDraftUniversity(e.target.value)}
            placeholder="Ví dụ: ĐH Giao thông Vận tải TP.HCM"
            className="w-full pl-10 pr-3.5 py-2.5 rounded-xl border border-slate-200 bg-slate-50 focus:bg-white focus:border-[#008689] text-xs font-semibold text-slate-800 outline-none"
          />
          <datalist id="profile-univ-list">
            <option value="Trường Đại học Giao thông Vận tải TP.HCM (UTH)" />
            <option value="Trường Đại học Bách khoa - ĐHQG TP.HCM" />
            <option value="Trường Đại học Khoa học Tự nhiên - ĐHQG TP.HCM" />
            <option value="Trường Đại học Công nghệ Thông tin - ĐHQG TP.HCM" />
            <option value="Trường Đại học Sư phạm Kỹ thuật TP.HCM" />
            <option value="Trường Đại học Kinh tế TP.HCM (UEH)" />
            <option value="Trường Đại học Cần Thơ" />
            <option value="Đại học Bách khoa Hà Nội" />
          </datalist>
        </div>
      </div>

      <div>
        <label className="block text-xs font-bold text-slate-700 uppercase tracking-wider mb-1.5">
          {isStudent ? 'Cơ sở học / Khu vực' : 'Phòng làm việc / Lab'}
        </label>
        <div className="relative flex items-center">
          <MapPin className="w-4 h-4 text-slate-400 absolute left-3.5" />
          <input
            data-testid="profile-office-input"
            type="text"
            value={draftOffice}
            onChange={(e) => setDraftOffice(e.target.value)}
            placeholder={isStudent ? 'Ví dụ: Cơ sở 1 - Bình Thạnh' : 'Ví dụ: P. A2-304, Lab AI'}
            className="w-full pl-10 pr-3.5 py-2.5 rounded-xl border border-slate-200 bg-slate-50 focus:bg-white focus:border-[#008689] text-xs font-semibold text-slate-800 outline-none"
          />
        </div>
      </div>
    </div>

    {/* Faculty & Department */}
    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
      <div>
        <label className="block text-xs font-bold text-slate-700 uppercase tracking-wider mb-1.5">
          {isStudent ? '2. Khoa / Khối lớp' : '2. Khoa / Viện đào tạo'}
        </label>
        <input
          data-testid="profile-faculty-input"
          type="text"
          list="profile-faculty-list"
          value={draftFaculty}
          onChange={(e) => setDraftFaculty(e.target.value)}
          placeholder="Ví dụ: Khoa Công nghệ thông tin"
          className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 bg-slate-50 focus:bg-white focus:border-[#008689] text-xs font-semibold text-slate-800 outline-none"
        />
        <datalist id="profile-faculty-list">
          <option value="Khoa Công nghệ Thông tin" />
          <option value="Khoa Kinh tế Vận tải" />
          <option value="Khoa Cơ khí" />
          <option value="Khoa Điện - Điện tử Viễn thông" />
          <option value="Khoa Công trình Giao thông" />
          <option value="Khoa Hàng hải" />
          <option value="Khoa Lý luận Chính trị" />
          <option value="Viện Đào tạo Chất lượng cao" />
        </datalist>
      </div>

      <div>
        <label className="block text-xs font-bold text-slate-700 uppercase tracking-wider mb-1.5">
          {isStudent ? '3. Ngành học / Chuyên ngành' : '3. Bộ môn trực thuộc'}
        </label>
        <input
          data-testid="profile-dept-input"
          type="text"
          list="profile-dept-list"
          value={draftDept}
          onChange={(e) => setDraftDept(e.target.value)}
          placeholder={isStudent ? 'Ví dụ: Công nghệ Thông tin' : 'Ví dụ: Bộ môn Kỹ thuật Phần mềm'}
          className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 bg-slate-50 focus:bg-white focus:border-[#008689] text-xs font-semibold text-slate-800 outline-none"
        />
        <datalist id="profile-dept-list">
          <option value="Bộ môn Kỹ thuật Phần mềm" />
          <option value="Bộ môn Hệ thống Thông tin" />
          <option value="Bộ môn Khoa học Máy tính & AI" />
          <option value="Bộ môn Mạng máy tính & Truyền thông" />
          <option value="Bộ môn Toán - Tin học" />
          <option value="Bộ môn Tư tưởng Hồ Chí Minh" />
          <option value="Bộ môn Kinh tế & Logistics" />
          <option value="Bộ môn Tiếng Anh học thuật" />
        </datalist>
      </div>
    </div>

    {/* Primary Subject */}
    <div>
      <label className="block text-xs font-bold text-slate-700 uppercase tracking-wider mb-1.5">
        {isStudent ? '4. Môn học đang ôn luyện' : '4. Học phần giảng dạy phụ trách chính'}
      </label>
      <input
        data-testid="profile-subjects-input"
        type="text"
        list="profile-subjects-list"
        value={draftSubjects}
        onChange={(e) => setDraftSubjects(e.target.value)}
        placeholder="Ví dụ: Trí tuệ Nhân tạo, Học máy, Cấu trúc Dữ liệu..."
        className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 bg-slate-50 focus:bg-white focus:border-[#008689] text-xs font-semibold text-slate-800 outline-none"
      />
      <datalist id="profile-subjects-list">
        <option value="Trí tuệ Nhân tạo, Học máy, Khoa học Dữ liệu" />
        <option value="Cấu trúc Dữ liệu & Giải thuật, Lập trình C++/Python" />
        <option value="Hệ điều hành, Mạng máy tính" />
        <option value="Cơ sở dữ liệu, Phân tích thiết kế hệ thống" />
        <option value="Tư tưởng Hồ Chí Minh, Triết học Mác - Lênin" />
        <option value="Địa lý Kinh tế, Logistics & Chuỗi cung ứng" />
        <option value="Tiếng Anh chuyên ngành, IELTS / VSTEP" />
      </datalist>
    </div>

    {/* Research Interests */}
    <div>
      <label className="block text-xs font-bold text-slate-700 uppercase tracking-wider mb-1.5">
        {isStudent ? '5. Sở thích & Lĩnh vực quan tâm' : '5. Hướng nghiên cứu chuyên sâu'}
      </label>
      <input
        data-testid="profile-research-input"
        type="text"
        value={draftResearch}
        onChange={(e) => setDraftResearch(e.target.value)}
        placeholder="Ví dụ: Large Language Models, Natural Language Processing, AI trong giáo dục..."
        className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 bg-slate-50 focus:bg-white focus:border-[#008689] text-xs font-semibold text-slate-800 outline-none"
      />
    </div>
  </div>
);
