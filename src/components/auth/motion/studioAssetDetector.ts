export type StudioAssetMatch =
  | { type: 'rive'; src: string; objectUrl?: string }
  | { type: 'lottie'; animationData: Record<string, unknown> };

const RIVE_PUBLIC_PATH = '/showcase/intro.riv';
const LOTTIE_PUBLIC_PATH = '/showcase/intro-lottie.json';

/**
 * Verifies a parsed JSON object conforms to Bodymovin / Lottie animation structure,
 * preventing Vite/Cloudflare SPA fallback HTML or malformed JSON from mounting.
 */
export function isValidLottieJson(data: unknown): data is Record<string, unknown> {
  if (!data || typeof data !== 'object' || Array.isArray(data)) return false;
  const obj = data as Record<string, unknown>;
  return (
    typeof obj.v === 'string' &&
    typeof obj.fr === 'number' &&
    Array.isArray(obj.layers) &&
    obj.layers.length > 0
  );
}

/**
 * Verifies binary header starts with Rive's 4-byte magic signature ("RIVE").
 */
export function isValidRiveBuffer(buffer: ArrayBuffer): boolean {
  if (!buffer || buffer.byteLength < 8) return false;
  const bytes = new Uint8Array(buffer, 0, 4);
  return (
    bytes[0] === 0x52 && // R
    bytes[1] === 0x49 && // I
    bytes[2] === 0x56 && // V
    bytes[3] === 0x45    // E
  );
}

/**
 * Probes `/showcase/intro.riv` and `/showcase/intro-lottie.json` safely,
 * ignoring SPA HTML 200 fallbacks when neither studio asset is deployed yet.
 */
export async function detectShowcaseStudioAsset(
  signal?: AbortSignal
): Promise<StudioAssetMatch | null> {
  try {
    const riveRes = await fetch(RIVE_PUBLIC_PATH, { signal });
    if (riveRes.ok) {
      const buf = await riveRes.arrayBuffer();
      if (isValidRiveBuffer(buf)) {
        const blobUrl = URL.createObjectURL(new Blob([buf], { type: 'application/octet-stream' }));
        return { type: 'rive', src: blobUrl, objectUrl: blobUrl };
      }
    }
  } catch {
    // Ignore aborted or missing optional .riv file
  }

  try {
    const lottieRes = await fetch(LOTTIE_PUBLIC_PATH, { signal });
    if (lottieRes.ok) {
      const ctype = (lottieRes.headers.get('content-type') || '').toLowerCase();
      if (!ctype.includes('text/html')) {
        const parsed: unknown = await lottieRes.json();
        if (isValidLottieJson(parsed)) {
          return { type: 'lottie', animationData: parsed };
        }
      }
    }
  } catch {
    // Ignore aborted or missing optional .json file
  }

  return null;
}

/** Parses a locally dropped `.riv` or `.json` studio file for instant preview. */
export async function parseDroppedStudioFile(file: File): Promise<StudioAssetMatch | null> {
  const lowerName = (file.name || '').toLowerCase();
  if (lowerName.endsWith('.riv')) {
    const buf = await file.arrayBuffer();
    if (!isValidRiveBuffer(buf)) return null;
    const blobUrl = URL.createObjectURL(new Blob([buf], { type: 'application/octet-stream' }));
    return { type: 'rive', src: blobUrl, objectUrl: blobUrl };
  }

  if (lowerName.endsWith('.json')) {
    const text = await file.text();
    const parsed: unknown = JSON.parse(text);
    if (!isValidLottieJson(parsed)) return null;
    return { type: 'lottie', animationData: parsed };
  }

  return null;
}
