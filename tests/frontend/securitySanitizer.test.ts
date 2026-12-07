import { describe, expect, it } from 'vitest';
import {
  sanitizeAvatarUri,
  sanitizeDeviceId,
  sanitizeStorageText,
  sanitizeTokenString,
  sanitizeUserProfileForStorage,
  validateTrustedApiInput,
  validateTrustedWsUrl,
} from '../../src/utils/securitySanitizer';

describe('securitySanitizer', () => {
  it('sanitizes plain text and strips HTML tags', () => {
    expect(sanitizeStorageText('<b>Xin chào</b> thế giới')).toBe('Xin chào thế giới');
    expect(sanitizeStorageText(123 as unknown)).toBe('');
  });

  it('validates avatar URIs against safe protocols only', () => {
    expect(sanitizeAvatarUri('https://example.com/a.png')).toBe('https://example.com/a.png');
    expect(sanitizeAvatarUri('/uploads/avatar.jpg')).toBe('/uploads/avatar.jpg');
    expect(sanitizeAvatarUri('data:image/png;base64,AAAA')).toBe('data:image/png;base64,AAAA');
    expect(sanitizeAvatarUri('javascript:alert(1)')).toBe('');
    expect(sanitizeAvatarUri('data:text/html;base64,PHNjcmlwdD4=')).toBe('');
  });

  it('validates JWT/session tokens and audio device IDs', () => {
    expect(sanitizeTokenString('eyJhbGciOi.payload_123.sig-456')).toBe(
      'eyJhbGciOi.payload_123.sig-456'
    );
    expect(sanitizeDeviceId('default:usb-mic_01')).toBe('default:usb-mic_01');
    expect(sanitizeDeviceId('***')).toBe('');
  });

  it('sanitizes UserProfile role and status fallbacks', () => {
    const cleaned = sanitizeUserProfileForStorage({
      id: 'u1',
      email: 'USER@UTH.EDU.VN',
      fullName: '<i>Cô Minh</i>',
      role: 'admin',
      avatarUrl: 'javascript:bad()',
    } as any);
    expect(cleaned.email).toBe('user@uth.edu.vn');
    expect(cleaned.fullName).toBe('Cô Minh');
    expect(cleaned.role).toBe('admin');
    expect(cleaned.avatarUrl).toBe('');
    expect(cleaned.status).toBe('active');
  });

  it('accepts trusted relative API paths and same-origin WebSocket URLs while rejecting untrusted hosts', () => {
    expect(validateTrustedApiInput('/api/v1/health')).toBe('/api/v1/health');
    expect(() => validateTrustedApiInput('ftp://evil.com/data')).toThrow();
    expect(() => validateTrustedApiInput('https://evil.example.com/steal')).toThrow();

    const sameOriginWs = `wss://${window.location.host}/ws/events`;
    expect(validateTrustedWsUrl(sameOriginWs)).toBe(sameOriginWs);
    expect(() => validateTrustedWsUrl('https://evil.com')).toThrow();
    expect(() => validateTrustedWsUrl('wss://evil.example.com/ws')).toThrow();
  });
});
