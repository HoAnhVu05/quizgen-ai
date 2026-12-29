import fs from 'node:fs';
import path from 'node:path';
import { describe, expect, it } from 'vitest';
import {
  clampInt,
  commitModerationDrafts,
  hasUnsavedPolicyChanges,
  mergeModerationWithDefaults,
  validateModerationPolicy,
} from '../../src/components/admin/policy/useUploadPolicy';
import {
  extractExamCourses,
  filterAdminExams,
} from '../../src/components/admin/exams/adminExamsFilter';
import {
  filterAdminForumPosts,
  parseAdminForumPost,
} from '../../src/components/admin/forum/useAdminForum';
import type { AdminExamItem } from '../../src/components/admin/adminTypes';

function collectTsxFiles(dir: string): string[] {
  const results: string[] = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) results.push(...collectTsxFiles(full));
    else if (entry.isFile() && entry.name.endsWith('.tsx')) results.push(full);
  }
  return results;
}

function countLines(relPath: string): number {
  const raw = fs.readFileSync(path.resolve(relPath), 'utf8');
  return raw.replace(/\r?\n$/, '').split(/\r?\n/).length;
}

describe('KT-5D Admin Academic & Community', () => {
  describe('useUploadPolicy pure helpers', () => {
    it('clamps values to bounds and falls back on non-numeric input', () => {
      expect(clampInt('5', 10, 100, 50)).toBe(10);
      expect(clampInt('250', 10, 100, 50)).toBe(100);
      expect(clampInt(42.6, 10, 100, 50)).toBe(43);
      expect(clampInt('42.6', 10, 100, 50)).toBe(42);
      expect(clampInt('', 10, 100, 50)).toBe(50);
      expect(clampInt('abc', 10, 100, 50)).toBe(50);
    });

    it('commits numeric drafts with bounds clamping and validates lock vs cooldown', () => {
      const base = mergeModerationWithDefaults({
        cooldown_strike_points: 4,
        lock_strike_points: 8,
        max_pdf_pages: 500,
      });

      const committed = commitModerationDrafts(base, {
        'mod:max_pdf_pages': '99999',
        'mod:cooldown_strike_points': '0',
        'mod:lock_strike_points': '10',
        'mod:nsfw_onnx_threshold_pct': '10',
      });
      expect(committed.max_pdf_pages).toBe(10000);
      expect(committed.cooldown_strike_points).toBe(1);
      expect(committed.lock_strike_points).toBe(10);
      expect(committed.nsfw_onnx_threshold_pct).toBe(15);
      expect(validateModerationPolicy(committed)).toBeNull();

      const invalid = { ...committed, cooldown_strike_points: 9, lock_strike_points: 5 };
      expect(validateModerationPolicy(invalid)).toContain('Điểm phạt Khóa TK');
    });

    it('detects unsaved changes (isDirty) for numeric drafts, empty drafts, reverts, and flags', () => {
      const saved = mergeModerationWithDefaults({
        strike_points_low: 1,
        max_pdf_pages: 500,
        nsfw_guard_enabled: true,
        ai_moderation_enabled: true,
      });

      expect(hasUnsavedPolicyChanges(saved, { ...saved }, {})).toBe(false);
      expect(hasUnsavedPolicyChanges(saved, { ...saved }, { 'mod:max_pdf_pages': '500' })).toBe(false);
      expect(hasUnsavedPolicyChanges(saved, { ...saved }, { 'mod:max_pdf_pages': '600' })).toBe(true);
      expect(hasUnsavedPolicyChanges(saved, { ...saved }, { 'mod:max_pdf_pages': '' })).toBe(true);
      expect(hasUnsavedPolicyChanges(saved, { ...saved, strike_points_low: 2 }, {})).toBe(true);
      expect(hasUnsavedPolicyChanges(saved, { ...saved, nsfw_guard_enabled: false }, {})).toBe(true);
      expect(hasUnsavedPolicyChanges(saved, { ...saved, ai_moderation_enabled: false }, {})).toBe(true);
    });
  });

  describe('adminExamsFilter helpers', () => {
    const sampleExams = [
      {
        examId: 'EX-01',
        courseName: 'Trí tuệ nhân tạo',
        title: 'Giữa kỳ AI',
        lecturer: 'Nguyễn Văn A',
        faculty: 'CNTT',
      },
      {
        examId: 'EX-02',
        courseName: 'Cơ sở dữ liệu',
        title: 'Cuối kỳ SQL',
        lecturer: 'Trần Thị B',
        faculty: 'Hệ thống thông tin',
      },
      {
        examId: 'EX-03',
        courseName: 'Cơ sở dữ liệu',
        title: 'Ôn tập Indexing',
        lecturer: 'Nguyễn Văn A',
        faculty: 'CNTT',
      },
    ] as AdminExamItem[];

    it('extracts unique courses sorted in Vietnamese locale order', () => {
      expect(extractExamCourses(sampleExams)).toEqual(['Cơ sở dữ liệu', 'Trí tuệ nhân tạo']);
    });

    it('filters exams by course, keyword, and both combined', () => {
      expect(filterAdminExams(sampleExams, '', 'all')).toHaveLength(3);
      expect(filterAdminExams(sampleExams, '', 'Cơ sở dữ liệu').map((e) => e.examId)).toEqual([
        'EX-02',
        'EX-03',
      ]);
      expect(filterAdminExams(sampleExams, 'nguyễn văn a', 'all').map((e) => e.examId)).toEqual([
        'EX-01',
        'EX-03',
      ]);
      expect(filterAdminExams(sampleExams, 'indexing', 'Cơ sở dữ liệu').map((e) => e.examId)).toEqual([
        'EX-03',
      ]);
      expect(filterAdminExams(sampleExams, 'EX-01', 'Cơ sở dữ liệu')).toEqual([]);
      expect(filterAdminExams(sampleExams, 'khong-ton-tai', 'all')).toEqual([]);
    });
  });

  describe('useAdminForum pure helpers', () => {
    const posts = [
      {
        id: 'p1',
        content: '<!--FORUM_META:{"title":"Thông báo thi"}-->\n**Nội dung** quan trọng về lịch thi',
        authorName: 'Ban Quản Trị',
        authorEmail: 'admin@uth.edu.vn',
        tag: 'Thông báo',
        isPinned: true,
        isHidden: false,
        commentsLocked: false,
      },
      {
        id: 'p2',
        content: 'Câu hỏi về `RAG` và chunking',
        authorName: 'Trần Minh',
        authorEmail: 'minh@uth.edu.vn',
        tag: 'Kỹ thuật',
        isPinned: false,
        isHidden: true,
        commentsLocked: false,
      },
      {
        id: 'p3',
        content: 'Thảo luận đã đóng bình luận',
        authorName: 'Lê Hoa',
        authorEmail: 'hoa@uth.edu.vn',
        tag: 'Thảo luận',
        isPinned: false,
        isHidden: false,
        commentsLocked: true,
      },
    ];

    it('parses meta header and strips inline markdown in plainPreview', () => {
      const parsed = parseAdminForumPost(posts[0]);
      expect(parsed.title).toBe('Thông báo thi');
      expect(parsed.plainPreview).toBe('Nội dung quan trọng về lịch thi');
      expect(parsed.metaHeader).toContain('FORUM_META');
    });

    it('filters posts by status (all/pinned/hidden/locked) combined with search', () => {
      expect(filterAdminForumPosts(posts, 'all', '')).toHaveLength(3);
      expect(filterAdminForumPosts(posts, 'pinned', '').map((p) => p.id)).toEqual(['p1']);
      expect(filterAdminForumPosts(posts, 'hidden', '').map((p) => p.id)).toEqual(['p2']);
      expect(filterAdminForumPosts(posts, 'locked', '').map((p) => p.id)).toEqual(['p3']);
      expect(filterAdminForumPosts(posts, 'hidden', 'rag').map((p) => p.id)).toEqual(['p2']);
      expect(filterAdminForumPosts(posts, 'pinned', 'lịch thi').map((p) => p.id)).toEqual(['p1']);
      expect(filterAdminForumPosts(posts, 'locked', 'admin@uth.edu.vn')).toEqual([]);
    });
  });

  describe('structural hygiene & modularity', () => {
    it('keeps split containers under 150 lines and free of window.confirm', () => {
      expect(countLines('src/components/admin/AdminUploadPolicyPanel.tsx')).toBeLessThan(150);
      expect(countLines('src/components/admin/AdminForumTab.tsx')).toBeLessThan(150);

      const forumDir = path.resolve('src/components/admin/forum');
      for (const file of fs.readdirSync(forumDir)) {
        const content = fs.readFileSync(path.join(forumDir, file), 'utf8');
        expect(content).not.toContain('window.confirm');
      }
      expect(fs.readFileSync(path.resolve('src/components/admin/AdminForumTab.tsx'), 'utf8')).not.toContain(
        'window.confirm'
      );
    });

    it('keeps zero legacy .db or ChromaDB labels inside src/components/admin TSX files', () => {
      const files = collectTsxFiles(path.resolve('src/components/admin'));
      const hits: string[] = [];
      for (const file of files) {
        if (/\.db\b|ChromaDB/.test(fs.readFileSync(file, 'utf8'))) {
          hits.push(path.relative(process.cwd(), file));
        }
      }
      expect(hits).toEqual([]);
    });
  });
});
