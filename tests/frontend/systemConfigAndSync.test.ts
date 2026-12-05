import { beforeEach, describe, expect, it } from 'vitest';
import { broadcastSystemConfig, getCachedSystemConfig } from '../../src/utils/systemConfig';
import {
  filterCleanQuestions,
  getExamMetaStorageKey,
  readLocalExamMeta,
  readLocalUpdatedAt,
  writeLocalExamMeta,
  writeLocalUpdatedAt,
} from '../../src/utils/workspaceSync';
import { getAvatarGradient, getInitials, saveUserAvatarSync, getUserAvatarUrl } from '../../src/utils/avatarHelper';

describe('systemConfig, workspaceSync & avatarHelper', () => {
  beforeEach(() => {
    localStorage.clear();
    sessionStorage.clear();
  });

  it('broadcasts and caches validated operational config values', () => {
    const next = broadcastSystemConfig({
      allow_registration: false,
      default_ai_model: 'gemini-2.5-pro',
      max_upload_mb: 50,
      peak_exam_mode: true,
    });
    expect(next.allow_registration).toBe(false);
    expect(next.default_ai_model).toBe('gemini-2.5-pro');
    expect(next.max_upload_mb).toBe(50);
    expect(next.peak_exam_mode).toBe(true);

    const cached = getCachedSystemConfig();
    expect(cached.max_upload_mb).toBe(50);
    expect(cached.peak_exam_mode).toBe(true);
  });

  it('reads/writes local exam metadata and workspace timestamps cleanly', () => {
    expect(getExamMetaStorageKey('u1')).toBe('quizgen_active_exam_meta_u1');
    writeLocalUpdatedAt('u1', 123456);
    expect(readLocalUpdatedAt('u1')).toBe(123456);

    writeLocalExamMeta('u1', { examTitle: 'Giữa kỳ Giải tích', examDuration: 60 });
    expect(readLocalExamMeta('u1')?.examTitle).toBe('Giữa kỳ Giải tích');

    const cleaned = filterCleanQuestions([
      { id: 'q-1', textbookName: 'X.pdf' },
      { id: 'q-real-99', textbookName: 'GiaoTrinhToan.pdf' },
    ]);
    expect(cleaned).toHaveLength(1);
    expect(cleaned[0].id).toBe('q-real-99');
  });

  it('computes deterministic avatar gradients, Vietnamese initials, and sync storage', () => {
    expect(getAvatarGradient('vu@uth.edu.vn')).toBe(getAvatarGradient('vu@uth.edu.vn'));
    expect(getInitials('TS. Hồ Anh Vũ')).toBe('AV');
    expect(getInitials('', 'minh@uth.edu.vn')).toBe('MI');

    saveUserAvatarSync('vu@uth.edu.vn', 'https://example.com/avatar.png');
    expect(getUserAvatarUrl('vu@uth.edu.vn')).toBe('https://example.com/avatar.png');
  });
});
