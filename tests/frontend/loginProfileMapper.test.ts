// @vitest-environment jsdom
import { describe, expect, it } from 'vitest';
import { mapBackendUserToProfile } from '../../src/components/auth/authHelpers';

describe('mapBackendUserToProfile', () => {
  it('preserves all detailed lecturer profile fields across login and re-login', () => {
    const profile = mapBackendUserToProfile(
      {
        id: 'usr-gv-001__staff',
        full_name: 'anti tân mập',
        email: 'tan@ut.edu.vn',
        academic_title: 'TS.',
        staff_id: 'GV-01234',
        academic_position: 'Trưởng bộ môn',
        university: 'Trường Đại học Giao thông Vận tải TP.HCM',
        faculty: 'Khoa Công nghệ Thông tin',
        department: 'Bộ môn Hệ thống Thông tin',
        phone_number: '0912345678',
        office_room: 'P.C2-305',
        primary_subjects: 'Trí tuệ Nhân tạo, Học máy',
        research_interests: 'LLM, NLP tiếng Việt',
        bio: 'Giảng viên phụ trách AI.',
        avatar_url: 'https://cdn.example.com/av.jpg',
        plan_tier: 'pro_year',
      },
      {
        email: 'tan@ut.edu.vn',
        role: 'lecturer',
        roleLabel: 'Giảng viên',
      }
    );

    expect(profile.staffId).toBe('GV-01234');
    expect(profile.academicPosition).toBe('Trưởng bộ môn');
    expect(profile.phoneNumber).toBe('0912345678');
    expect(profile.officeRoom).toBe('P.C2-305');
    expect(profile.primarySubjects).toBe('Trí tuệ Nhân tạo, Học máy');
    expect(profile.researchInterests).toBe('LLM, NLP tiếng Việt');
    expect(profile.bio).toBe('Giảng viên phụ trách AI.');
    expect(profile.avatarUrl).toBe('https://cdn.example.com/av.jpg');
    expect(profile.planTier).toBe('PRO_YEAR');
  });
});
