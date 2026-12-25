export interface AuroraRenderParams {
  timeSec: number;
  primaryHex: string;
  secondaryHex: string;
  baseHex: string;
  shockwave: number;
  shockOriginX: number;
  shockOriginY: number;
  warp: number;
}

export interface AuroraRenderer {
  render: (params: AuroraRenderParams) => void;
  dispose: () => void;
}

const VERTEX_SHADER = `
attribute vec2 aPos;
varying vec2 vUv;
void main() {
  vUv = aPos * 0.5 + 0.5;
  gl_Position = vec4(aPos, 0.0, 1.0);
}
`;

const FRAGMENT_SHADER = `
precision mediump float;
varying vec2 vUv;

uniform vec2 uResolution;
uniform float uTime;
uniform vec3 uPrimaryColor;
uniform vec3 uSecondaryColor;
uniform vec3 uBaseColor;
uniform float uShockwave;
uniform vec2 uShockOrigin;
uniform float uWarp;

float hash21(vec2 p) {
  p = fract(p * vec2(123.34, 456.21));
  p += dot(p, p + 45.32);
  return fract(p.x * p.y);
}

float valueNoise(vec2 p) {
  vec2 i = floor(p);
  vec2 f = fract(p);
  vec2 u = f * f * (3.0 - 2.0 * f);
  float a = hash21(i);
  float b = hash21(i + vec2(1.0, 0.0));
  float c = hash21(i + vec2(0.0, 1.0));
  float d = hash21(i + vec2(1.0, 1.0));
  return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

float fbm(vec2 p) {
  float v = 0.0;
  float amp = 0.5;
  mat2 rot = mat2(0.8, 0.6, -0.6, 0.8);
  for (int i = 0; i < 3; i++) {
    v += amp * valueNoise(p);
    p = rot * p * 2.05;
    amp *= 0.5;
  }
  return v;
}

vec3 sampleAurora(vec2 uv, float t) {
  vec2 p = uv * vec2(uResolution.x / uResolution.y, 1.0);
  vec2 q = vec2(fbm(p * 1.4 + vec2(t * 0.08, -t * 0.05)), fbm(p * 1.4 + vec2(3.2, -t * 0.07)));
  float f = fbm(p * 1.9 + q * 1.65 + vec2(-t * 0.04, t * 0.06));

  float breathe = 0.5 + 0.5 * sin(t * 0.7);
  vec2 spotCenter = vec2(0.5 + sin(t * 0.35) * 0.06, 0.52 + cos(t * 0.28) * 0.04);
  float dist = length((uv - spotCenter) * vec2(uResolution.x / uResolution.y, 1.0));
  float spot = exp(-dist * dist * (1.85 - 0.2 * breathe));

  vec3 col = uBaseColor;
  col += uPrimaryColor * spot * (0.28 + 0.38 * f);
  col += uSecondaryColor * smoothstep(0.25, 0.85, f) * spot * 0.42;

  // Top counter-rim glow
  float rim = exp(-length((uv - vec2(0.22, 0.12)) * vec2(1.4, 1.0)) * 2.4);
  col += uSecondaryColor * rim * 0.18;

  // Architectural micro dot grid fading radially
  vec2 gridUv = fract(uv * vec2(38.0, 21.375)) - 0.5;
  float dotMask = smoothstep(0.085, 0.03, length(gridUv));
  float radialFade = smoothstep(0.85, 0.15, dist);
  col += vec3(0.75, 0.85, 0.95) * dotMask * radialFade * 0.045;

  return col;
}

void main() {
  vec2 uv = vUv;
  float aspect = uResolution.x / uResolution.y;

  // Expanding GPU shockwave displacement + subtle chromatic RGB aberration
  vec2 origin = vec2(uShockOrigin.x, 1.0 - uShockOrigin.y);
  vec2 toUv = uv - origin;
  vec2 corr = vec2(toUv.x * aspect, toUv.y);
  float r = length(corr) + 0.0001;
  vec2 dir = toUv / r;

  float shockRadius = uShockwave * 1.15;
  float band = exp(-pow((r - shockRadius) * 14.0, 2.0)) * sin((1.0 - uShockwave) * 3.14159);
  float chromaOffset = band * 0.016 + uWarp * 0.009;

  vec2 uvR = uv + dir * chromaOffset + (uv - 0.5) * uWarp * 0.035;
  vec2 uvG = uv + dir * (chromaOffset * 0.35);
  vec2 uvB = uv - dir * chromaOffset - (uv - 0.5) * uWarp * 0.02;

  float cr = sampleAurora(uvR, uTime).r;
  float cg = sampleAurora(uvG, uTime).g;
  float cb = sampleAurora(uvB, uTime).b;
  vec3 col = vec3(cr, cg, cb);

  // Add luminous plasma shock ring + high-speed warp streaks
  col += mix(uSecondaryColor, vec3(1.0), 0.45) * max(0.0, band) * 0.55;

  if (uWarp > 0.005) {
    vec2 cen = uv - 0.5;
    float ang = atan(cen.y, cen.x * aspect);
    float rad = length(vec2(cen.x * aspect, cen.y));
    float rays = smoothstep(0.72, 0.99, valueNoise(vec2(ang * 26.0, rad * 4.0 - uTime * 9.0)));
    col += mix(uPrimaryColor, uSecondaryColor, 0.6) * rays * smoothstep(0.1, 0.75, rad) * uWarp * 0.75;
  }

  // Vignette & procedural film grain to eliminate 8-bit dark banding
  float vig = smoothstep(1.15, 0.38, length((uv - 0.5) * vec2(1.25, 1.05)));
  col *= mix(0.28, 1.0, vig);
  float grain = (hash21(gl_FragCoord.xy + fract(uTime * 17.3) * 97.0) - 0.5) * 0.016;
  col += grain;

  gl_FragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
`;

export function hexToRgb01(hex: string): [number, number, number] {
  const clean = (hex || '#008689').trim().replace('#', '');
  const full =
    clean.length === 3
      ? clean
          .split('')
          .map((c) => c + c)
          .join('')
      : clean.padEnd(6, '0').slice(0, 6);
  const n = Number.parseInt(full, 16);
  if (Number.isNaN(n)) return [0, 0.525, 0.537];
  return [((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255];
}

function compileShader(
  gl: WebGLRenderingContext,
  type: number,
  src: string
): WebGLShader | null {
  const shader = gl.createShader(type);
  if (!shader) return null;
  gl.shaderSource(shader, src);
  gl.compileShader(shader);
  if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
    gl.deleteShader(shader);
    return null;
  }
  return shader;
}

function createCanvas2DFallback(canvas: HTMLCanvasElement): AuroraRenderer {
  let ctx: CanvasRenderingContext2D | null = null;
  try {
    ctx = canvas.getContext('2d');
  } catch {
    ctx = null;
  }

  return {
    render: (params) => {
      if (!ctx) return;
      const { width, height } = canvas;
      ctx.fillStyle = params.baseHex || '#030712';
      ctx.fillRect(0, 0, width, height);

      const g = ctx.createRadialGradient(
        width * 0.5,
        height * 0.52,
        10,
        width * 0.5,
        height * 0.52,
        width * 0.58
      );
      g.addColorStop(0, `${params.primaryHex}55`);
      g.addColorStop(0.55, `${params.secondaryHex}22`);
      g.addColorStop(1, 'transparent');
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, width, height);
    },
    dispose: () => {},
  };
}

/**
 * Compiles a GPU WebGL fragment shader rendering animated plasma aurora,
 * shockwaves, warp streaks, and film grain, falling back smoothly to Canvas2D.
 */
export function createAuroraRenderer(canvas: HTMLCanvasElement): AuroraRenderer {
  let gl: WebGLRenderingContext | null = null;
  try {
    gl =
      (canvas.getContext('webgl', { alpha: false, antialias: false }) as WebGLRenderingContext | null) ||
      (canvas.getContext('experimental-webgl', { alpha: false, antialias: false }) as WebGLRenderingContext | null);
  } catch {
    gl = null;
  }

  if (!gl) {
    return createCanvas2DFallback(canvas);
  }

  const vs = compileShader(gl, gl.VERTEX_SHADER, VERTEX_SHADER);
  const fs = compileShader(gl, gl.FRAGMENT_SHADER, FRAGMENT_SHADER);
  if (!vs || !fs) {
    if (vs) gl.deleteShader(vs);
    if (fs) gl.deleteShader(fs);
    return createCanvas2DFallback(canvas);
  }

  const program = gl.createProgram();
  if (!program) {
    gl.deleteShader(vs);
    gl.deleteShader(fs);
    return createCanvas2DFallback(canvas);
  }

  gl.attachShader(program, vs);
  gl.attachShader(program, fs);
  gl.linkProgram(program);

  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
    gl.deleteProgram(program);
    gl.deleteShader(vs);
    gl.deleteShader(fs);
    return createCanvas2DFallback(canvas);
  }

  const buffer = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
  gl.bufferData(
    gl.ARRAY_BUFFER,
    new Float32Array([-1, -1, 1, -1, -1, 1, -1, 1, 1, -1, 1, 1]),
    gl.STATIC_DRAW
  );

  const aPosLoc = gl.getAttribLocation(program, 'aPos');
  const uResolution = gl.getUniformLocation(program, 'uResolution');
  const uTime = gl.getUniformLocation(program, 'uTime');
  const uPrimaryColor = gl.getUniformLocation(program, 'uPrimaryColor');
  const uSecondaryColor = gl.getUniformLocation(program, 'uSecondaryColor');
  const uBaseColor = gl.getUniformLocation(program, 'uBaseColor');
  const uShockwave = gl.getUniformLocation(program, 'uShockwave');
  const uShockOrigin = gl.getUniformLocation(program, 'uShockOrigin');
  const uWarp = gl.getUniformLocation(program, 'uWarp');

  const webgl = gl;
  return {
    render: (params) => {
      webgl.viewport(0, 0, canvas.width, canvas.height);
      webgl.useProgram(program);
      webgl.bindBuffer(webgl.ARRAY_BUFFER, buffer);
      webgl.enableVertexAttribArray(aPosLoc);
      webgl.vertexAttribPointer(aPosLoc, 2, webgl.FLOAT, false, 0, 0);

      const p = hexToRgb01(params.primaryHex);
      const s = hexToRgb01(params.secondaryHex);
      const b = hexToRgb01(params.baseHex);

      webgl.uniform2f(uResolution, canvas.width, canvas.height);
      webgl.uniform1f(uTime, params.timeSec);
      webgl.uniform3f(uPrimaryColor, p[0], p[1], p[2]);
      webgl.uniform3f(uSecondaryColor, s[0], s[1], s[2]);
      webgl.uniform3f(uBaseColor, b[0], b[1], b[2]);
      webgl.uniform1f(uShockwave, params.shockwave);
      webgl.uniform2f(uShockOrigin, params.shockOriginX, params.shockOriginY);
      webgl.uniform1f(uWarp, params.warp);

      webgl.drawArrays(webgl.TRIANGLES, 0, 6);
    },
    dispose: () => {
      webgl.deleteBuffer(buffer);
      webgl.deleteProgram(program);
      webgl.deleteShader(vs);
      webgl.deleteShader(fs);
    },
  };
}
