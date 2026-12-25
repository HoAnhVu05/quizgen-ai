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
    p = rot * p * 2.02;
    amp *= 0.5;
  }
  return v;
}

vec3 sampleDaylightPrism(vec2 uv, float t) {
  vec2 p = uv * vec2(uResolution.x / uResolution.y, 1.0);
  vec2 q = vec2(fbm(p * 1.25 + vec2(t * 0.06, -t * 0.04)), fbm(p * 1.25 + vec2(2.7, t * 0.05)));
  float f = fbm(p * 1.65 + q * 1.45 + vec2(-t * 0.035, t * 0.045));

  // Luminous pearl & sky mist daylight base
  vec3 pearl = mix(uBaseColor, vec3(0.955, 0.975, 0.996), 0.7);
  vec3 prismTintA = mix(vec3(0.92, 0.98, 0.99), uPrimaryColor, 0.22);
  vec3 prismTintB = mix(vec3(0.95, 0.94, 1.0), uSecondaryColor, 0.24);

  vec2 center = vec2(0.5 + sin(t * 0.32) * 0.07, 0.48 + cos(t * 0.26) * 0.05);
  float dist = length((uv - center) * vec2(uResolution.x / uResolution.y, 1.0));
  float auroraWave = smoothstep(0.22, 0.86, f);

  vec3 col = mix(pearl, prismTintA, auroraWave * 0.72);
  col = mix(col, prismTintB, smoothstep(0.38, 0.92, q.x) * 0.48);

  // Soft volumetric center pearl highlight for glass depth
  float coreGlow = exp(-dist * dist * 1.9);
  col = mix(col, vec3(1.0, 1.0, 1.0), coreGlow * 0.48);

  // Subtle architectural slate micro dot matrix fading near edges
  vec2 gridUv = fract(uv * vec2(36.0, 20.25)) - 0.5;
  float dotMask = smoothstep(0.08, 0.03, length(gridUv));
  float radialFade = smoothstep(0.95, 0.12, dist);
  col = mix(col, mix(vec3(0.58, 0.64, 0.72), uPrimaryColor, 0.35), dotMask * radialFade * 0.14);

  return col;
}

void main() {
  vec2 uv = vUv;
  float aspect = uResolution.x / uResolution.y;

  // Gentle refractive prism shockwave on Match-Cuts
  vec2 origin = vec2(uShockOrigin.x, 1.0 - uShockOrigin.y);
  vec2 toUv = uv - origin;
  vec2 corr = vec2(toUv.x * aspect, toUv.y);
  float r = length(corr) + 0.0001;
  vec2 dir = toUv / r;

  float shockRadius = uShockwave * 1.15;
  float band = exp(-pow((r - shockRadius) * 14.0, 2.0)) * sin((1.0 - uShockwave) * 3.14159);
  float shift = band * 0.011 + uWarp * 0.006;

  float cr = sampleDaylightPrism(uv + dir * shift, uTime).r;
  float cg = sampleDaylightPrism(uv + dir * (shift * 0.3), uTime).g;
  float cb = sampleDaylightPrism(uv - dir * shift, uTime).b;
  vec3 col = vec3(cr, cg, cb);

  // Pastel prismatic halo along shockwave ring
  vec3 ringTint = mix(uPrimaryColor, uSecondaryColor, 0.5);
  col = mix(col, mix(vec3(1.0), ringTint, 0.35), max(0.0, band) * 0.35);

  // Crisp subtle framing tint at outer vignette edges
  float vig = smoothstep(0.42, 1.25, length((uv - 0.5) * vec2(1.2, 1.0)));
  col = mix(col, mix(vec3(0.92, 0.95, 0.98), uPrimaryColor, 0.08), vig * 0.45);

  // Subtle film grain to prevent gradient banding
  float grain = (hash21(gl_FragCoord.xy + fract(uTime * 15.7) * 89.0) - 0.5) * 0.01;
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
      const bg = ctx.createLinearGradient(0, 0, width, height);
      bg.addColorStop(0, '#F8FAFC');
      bg.addColorStop(0.55, '#EEF6FF');
      bg.addColorStop(1, '#F5F3FF');
      ctx.fillStyle = bg;
      ctx.fillRect(0, 0, width, height);

      const g = ctx.createRadialGradient(
        width * 0.5,
        height * 0.48,
        12,
        width * 0.5,
        height * 0.48,
        width * 0.58
      );
      g.addColorStop(0, `${params.primaryHex}24`);
      g.addColorStop(0.55, `${params.secondaryHex}16`);
      g.addColorStop(1, 'transparent');
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, width, height);
    },
    dispose: () => {},
  };
}

/**
 * Compiles a GPU WebGL fragment shader rendering a bright Daylight Prismatic
 * Pearl aurora background synchronized to active seasonal theme colors.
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
