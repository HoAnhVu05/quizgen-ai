import { describe, expect, it, vi, afterEach } from 'vitest';
import {
  detectShowcaseStudioAsset,
  isValidLottieJson,
  isValidRiveBuffer,
} from '../../src/components/auth/motion/studioAssetDetector';
import {
  SHOWCASE_MOTION_VERSIONS,
  parseMotionVersion,
} from '../../src/components/auth/motion/ShowcaseVersionHost';

describe('studioAssetDetector (Lottie & Rive auto-detection)', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('validates real Bodymovin/Jitter Lottie JSON and rejects arbitrary objects', () => {
    expect(
      isValidLottieJson({
        v: '5.10.2',
        fr: 60,
        ip: 0,
        op: 120,
        layers: [{ ty: 4, nm: 'Shape Layer 1' }],
      })
    ).toBe(true);

    expect(isValidLottieJson({ v: '5.10.2', fr: 60, layers: [] })).toBe(false);
    expect(isValidLottieJson(null)).toBe(false);
    expect(isValidLottieJson('<html></html>')).toBe(false);
  });

  it('validates RIVE magic header and rejects HTML SPA fallbacks', () => {
    const validRive = new Uint8Array([0x52, 0x49, 0x56, 0x45, 0x07, 0x00, 0x01, 0x02]).buffer;
    expect(isValidRiveBuffer(validRive)).toBe(true);

    const htmlFallback = new TextEncoder().encode('<!DOCTYPE html><html>').buffer;
    expect(isValidRiveBuffer(htmlFallback)).toBe(false);
    expect(isValidRiveBuffer(new ArrayBuffer(3))).toBe(false);
  });

  it('returns null cleanly when SPA fallback returns 200 text/html for missing studio files', async () => {
    const htmlBytes = new TextEncoder().encode('<!DOCTYPE html><html></html>').buffer;
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      headers: { get: () => 'text/html; charset=utf-8' },
      arrayBuffer: async () => htmlBytes,
      json: async () => ({}),
    });
    vi.stubGlobal('fetch', fetchMock);

    const result = await detectShowcaseStudioAsset();
    expect(result).toBeNull();
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it('detects valid Lottie JSON when `/showcase/intro-lottie.json` exists', async () => {
    const htmlBytes = new TextEncoder().encode('<!DOCTYPE html>').buffer;
    const sampleLottie = {
      v: '5.12.0',
      fr: 60,
      layers: [{ ty: 4, nm: 'Hero' }],
    };

    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        headers: { get: () => 'text/html' },
        arrayBuffer: async () => htmlBytes,
      })
      .mockResolvedValueOnce({
        ok: true,
        headers: { get: () => 'application/json' },
        json: async () => sampleLottie,
      });
    vi.stubGlobal('fetch', fetchMock);

    const result = await detectShowcaseStudioAsset();
    expect(result).toEqual({ type: 'lottie', animationData: sampleLottie });
  });

  it('registers all six showcase motion versions v1..v6 and defaults invalid query params to v6', () => {
    expect(SHOWCASE_MOTION_VERSIONS.map((v) => v.id)).toEqual(['v1', 'v2', 'v3', 'v4', 'v5', 'v6']);
    expect(parseMotionVersion('v1')).toBe('v1');
    expect(parseMotionVersion('v5')).toBe('v5');
    expect(parseMotionVersion('invalid')).toBe('v6');
    expect(parseMotionVersion(null)).toBe('v6');
  });
});
