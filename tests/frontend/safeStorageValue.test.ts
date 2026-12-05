import { describe, expect, it } from 'vitest';
import {
  normalizeAllowlistedAscii,
  normalizeSafeUnicodeText,
  sanitizeStorageProfile,
  serializeSafeStorageObject,
} from '../../src/utils/safeStorageValue';

describe('safeStorageValue', () => {
  it('filters non-allowlisted ASCII characters and trims tokens safely', () => {
    expect(normalizeAllowlistedAscii('  abc.123_XYZ-token+/=  ')).toBe('abc.123_XYZ-token+/=');
    expect(normalizeAllowlistedAscii('user@uth.edu.vn<script>alert(1)</script>')).toBe(
      'user@uth.edu.vnscriptalert1/script'
    );
    expect(normalizeAllowlistedAscii('abc<>"\'\n\tdef')).toBe('abcdef');
    expect(normalizeAllowlistedAscii(null)).toBe('');
  });

  it('preserves Vietnamese Unicode while stripping HTML angle brackets and control chars', () => {
    expect(normalizeSafeUnicodeText('  TS. Hồ Anh Vũ <script>  ')).toBe('TS. Hồ Anh Vũ script');
    expect(normalizeSafeUnicodeText('Bài giảng\u0000\u0007 Chương 1')).toBe('Bài giảng Chương 1');
    expect(normalizeSafeUnicodeText(undefined)).toBe('');
  });

  it('sanitizes restored user profiles while preserving roles and arrays', () => {
    const profile = sanitizeStorageProfile<{
      id: string;
      email: string;
      fullName: string;
      role: string;
      tags: string[];
      active: boolean;
      level: number;
    }>({
      id: 'usr-101<script>',
      email: 'giangvien@uth.edu.vn',
      fullName: 'PGS.TS. Nguyễn Văn An',
      role: 'lecturer',
      tags: ['Toán học', '<a>Giải tích</a>'],
      active: true,
      level: 3,
    });

    expect(profile).not.toBeNull();
    expect(profile?.id).toBe('usr-101script');
    expect(profile?.email).toBe('giangvien@uth.edu.vn');
    expect(profile?.fullName).toBe('PGS.TS. Nguyễn Văn An');
    expect(profile?.tags).toEqual(['Toán học', 'aGiải tích/a']);
    expect(profile?.active).toBe(true);
    expect(profile?.level).toBe(3);
    expect(sanitizeStorageProfile(['invalid'])).toBeNull();
  });

  it('serializes nested maps, string arrays, and objects cleanly to JSON', () => {
    const jsonStr = serializeSafeStorageObject({
      'user@uth.edu.vn': {
        fullName: 'Hồ Anh Vũ',
        university: 'UTH',
      },
      tags: ['Toán', '<script>x</script>'],
      count: 2,
      valid: true,
    });
    const parsed = JSON.parse(jsonStr);
    expect(parsed['user@uth.edu.vn'].fullName).toBe('Hồ Anh Vũ');
    expect(parsed.tags).toEqual(['Toán', 'scriptx/script']);
    expect(parsed.count).toBe(2);
    expect(parsed.valid).toBe(true);
  });

  it('preserves base64 avatar data URIs larger than 64KB without truncating', () => {
    const largeBase64 = `data:image/jpeg;base64,${'A'.repeat(90000)}`;
    const jsonStr = serializeSafeStorageObject({
      'peer@uth.edu.vn': largeBase64,
    });
    const parsed = JSON.parse(jsonStr);
    expect(parsed['peer@uth.edu.vn'].length).toBe(largeBase64.length);

    const profile = sanitizeStorageProfile<{ avatarUrl: string }>({
      id: 'u1',
      email: 'peer@uth.edu.vn',
      avatarUrl: largeBase64,
    });
    expect(profile?.avatarUrl.length).toBe(largeBase64.length);
  });
});
