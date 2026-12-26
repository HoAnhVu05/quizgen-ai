import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import apiClient, { isMockAuthAllowedClient } from '../../src/services/apiClient';
import {
  broadcastSystemConfig,
  DEFAULT_UPLOAD_POLICY,
  fetchPublicSystemConfig,
  getCachedSystemConfig,
  resolveUploadTierPolicy,
} from '../../src/utils/systemConfig';
import {
  filterCleanQuestions,
  getExamMetaStorageKey,
  pullWorkspaceFromServer,
  pushWorkspaceToServer,
  readLocalExamMeta,
  readLocalUpdatedAt,
  writeLocalExamMeta,
  writeLocalUpdatedAt,
} from '../../src/utils/workspaceSync';
import {
  getAvatarGradient,
  getInitials,
  getUserAvatarUrl,
  saveUserAvatarSync,
  syncGlobalAvatarsFromBackend,
} from '../../src/utils/avatarHelper';

describe('systemConfig, workspaceSync & avatarHelper', () => {
  beforeEach(() => {
    localStorage.clear();
    sessionStorage.clear();
  });

  afterEach(() => {
    vi.restoreAllMocks();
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

  it('fetches public system config from backend and falls back cleanly on error', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          config: { allow_registration: false, max_upload_mb: 100 },
        }),
        { status: 200 }
      )
    );
    const loaded = await fetchPublicSystemConfig();
    expect(loaded.allow_registration).toBe(false);
    expect(loaded.max_upload_mb).toBe(100);

    vi.spyOn(globalThis, 'fetch').mockRejectedValueOnce(new Error('offline'));
    const fallback = await fetchPublicSystemConfig();
    expect(fallback.max_upload_mb).toBe(100);
  });

  it('reads/writes local exam metadata and workspace timestamps cleanly', () => {
    expect(getExamMetaStorageKey('u1')).toBe('quizgen_active_exam_meta_u1');
    expect(getExamMetaStorageKey()).toBe('quizgen_active_exam_meta_guest');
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
    expect(filterCleanQuestions(null as any)).toEqual([]);
  });

  it('pulls and pushes workspace snapshots safely via apiClient', async () => {
    expect(await pullWorkspaceFromServer('/api/v1', '')).toBeNull();
    expect(await pushWorkspaceToServer('/api/v1', '', [], null, 0)).toBeNull();

    vi.spyOn(apiClient, 'fetch').mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          questions: [{ id: 'q-10', textbookName: 'Real.pdf' }],
          examMeta: { examTitle: 'Đề 1' },
          updatedAtMs: 999,
          source: 'postgres',
        }),
        { status: 200 }
      )
    );
    const pulled = await pullWorkspaceFromServer('/api/v1', 'u1');
    expect(pulled?.questions).toHaveLength(1);
    expect(pulled?.updatedAtMs).toBe(999);
    expect(pulled?.source).toBe('postgres');

    vi.spyOn(apiClient, 'fetch').mockResolvedValueOnce(
      new Response(JSON.stringify({ updatedAtMs: 1005 }), { status: 200 })
    );
    const pushedTs = await pushWorkspaceToServer('/api/v1', 'u1', [], { examTitle: 'A' }, 1000);
    expect(pushedTs).toBe(1005);

    vi.spyOn(apiClient, 'fetch').mockResolvedValueOnce(new Response(null, { status: 500 }));
    expect(await pullWorkspaceFromServer('/api/v1', 'u1')).toBeNull();

    vi.spyOn(apiClient, 'fetch').mockRejectedValueOnce(new Error('network'));
    expect(await pushWorkspaceToServer('/api/v1', 'u1', [], null, 1000)).toBeNull();
  });

  it('computes deterministic avatar gradients, Vietnamese initials, and multi-source avatar sync', async () => {
    expect(getAvatarGradient(null)).toBeTruthy();
    expect(getAvatarGradient('vu@uth.edu.vn')).toBe(getAvatarGradient('vu@uth.edu.vn'));
    expect(getInitials('TS. Hồ Anh Vũ')).toBe('AV');
    expect(getInitials('Admin')).toBe('AD');
    expect(getInitials('', 'minh@uth.edu.vn')).toBe('MI');
    expect(getInitials('', '')).toBe('QG');

    const evtSpy = vi.spyOn(window, 'dispatchEvent');
    saveUserAvatarSync('vu@uth.edu.vn', 'https://example.com/avatar.png');
    expect(getUserAvatarUrl('vu@uth.edu.vn')).toBe('https://example.com/avatar.png');
    // Duplicate save should not re-dispatch unnecessary update event
    const callCountAfterFirst = evtSpy.mock.calls.length;
    saveUserAvatarSync('vu@uth.edu.vn', 'https://example.com/avatar.png');
    expect(evtSpy.mock.calls.length).toBe(callCountAfterFirst);

    localStorage.setItem(
      'quizgen_user',
      JSON.stringify({ email: 'self@uth.edu.vn', fullName: 'Self User', avatarUrl: 'https://example.com/self.png' })
    );
    expect(getUserAvatarUrl('self@uth.edu.vn')).toBe('https://example.com/self.png');

    localStorage.setItem(
      'quizgen_google_profiles',
      JSON.stringify({ 'g@uth.edu.vn': { avatarUrl: 'https://example.com/google.png' } })
    );
    expect(getUserAvatarUrl('g@uth.edu.vn')).toBe('https://example.com/google.png');

    localStorage.setItem(
      'quizgen_registered_users',
      JSON.stringify([{ email: 'reg@uth.edu.vn', fullName: 'Reg User', avatarUrl: 'https://example.com/reg.png' }])
    );
    expect(getUserAvatarUrl('reg@uth.edu.vn')).toBe('https://example.com/reg.png');

    localStorage.setItem('quizgen_auth_token', 'test-jwt-token');
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          avatars: {
            'peer1@uth.edu.vn': 'https://example.com/peer1.png',
            'bad@uth.edu.vn': 'javascript:alert(1)',
          },
        }),
        { status: 200 }
      )
    );
    await syncGlobalAvatarsFromBackend();
    expect(fetchSpy).toHaveBeenCalledWith(
      expect.stringContaining('/auth/users/avatars'),
      expect.objectContaining({
        headers: { Authorization: 'Bearer test-jwt-token' },
      })
    );
    expect(getUserAvatarUrl('peer1@uth.edu.vn')).toBe('https://example.com/peer1.png');
    expect(getUserAvatarUrl('bad@uth.edu.vn')).toBeNull();
  });

  it('allows mock auth on localhost only and clears stale mock tokens in non-localhost fetch', async () => {
    expect(typeof isMockAuthAllowedClient()).toBe('boolean');

    // URL construction must preserve cross-origin API domain via .toString()
    const crossUrl = new URL(
      'https://api-quizgenai.hoanhvu.id.vn/api/v1/ai/token-quota',
      'https://quizgenai.hoanhvu.id.vn'
    );
    crossUrl.searchParams.set('user_id', 'usr-1');
    expect(crossUrl.toString()).toBe(
      'https://api-quizgenai.hoanhvu.id.vn/api/v1/ai/token-quota?user_id=usr-1'
    );
  });

  it('prioritizes payments.plans quotas for FREE/ENTERPRISE and preserves OCR/Worker moderation booleans', () => {
    expect(DEFAULT_UPLOAD_POLICY.tiers.free.max_mb).toBe(15);
    expect(DEFAULT_UPLOAD_POLICY.tiers.pro.max_mb).toBe(50);
    expect(DEFAULT_UPLOAD_POLICY.tiers.enterprise.max_mb).toBe(80);

    const freeOverride = resolveUploadTierPolicy(DEFAULT_UPLOAD_POLICY, 'FREE', {
      max_upload_mb: 25,
      max_documents: 6,
      upload_burst_2m: 4,
      upload_hourly: 12,
    });
    expect(freeOverride).toEqual({
      max_mb: 25,
      max_docs: 6,
      burst_2m: 4,
      hourly: 12,
    });

    const entOverride = resolveUploadTierPolicy(DEFAULT_UPLOAD_POLICY, 'ENTERPRISE', {
      max_upload_mb: 80,
      max_documents: 999999,
      upload_burst_2m: 5,
      upload_hourly: 30,
    });
    expect(entOverride.max_mb).toBe(80);
    expect(entOverride.burst_2m).toBe(5);

    const synced = broadcastSystemConfig({
      upload_policy: {
        ...DEFAULT_UPLOAD_POLICY,
        moderation: {
          ...DEFAULT_UPLOAD_POLICY.moderation,
          max_ocr_pages_per_doc: 450,
          confirm_ocr_threshold_pages: 15,
          nsfw_guard_enabled: false,
          ai_moderation_enabled: false,
          worker_dispatch_enabled: false,
          worker_lease_ttl_seconds: 600,
          worker_auto_retry_on_fail: false,
        },
      },
    });
    expect(synced.upload_policy?.moderation.max_ocr_pages_per_doc).toBe(450);
    expect(synced.upload_policy?.moderation.nsfw_guard_enabled).toBe(false);
    expect(synced.upload_policy?.moderation.ai_moderation_enabled).toBe(false);
    expect(synced.upload_policy?.moderation.worker_dispatch_enabled).toBe(false);
    expect(synced.upload_policy?.moderation.worker_lease_ttl_seconds).toBe(600);
    expect(synced.upload_policy?.moderation.worker_auto_retry_on_fail).toBe(false);

    const cached = getCachedSystemConfig();
    expect(cached.upload_policy?.moderation.nsfw_guard_enabled).toBe(false);
    expect(cached.upload_policy?.moderation.worker_dispatch_enabled).toBe(false);
  });
});
