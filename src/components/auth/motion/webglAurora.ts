export interface AuroraRenderParams {
  timeSec: number;
  primaryHex: string;
  secondaryHex: string;
  baseHex: string;
  lightX: number;
  lightY: number;
  rayIntensity: number;
  caustic: number;
  shockwave: number;
  shockOriginX: number;
  shockOriginY: number;
  warp: number;
  chroma: number;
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
uniform vec2 uLightPos;
uniform float uRayIntensity;
uniform float uCaustic;
uniform float uShockwave;
uniform vec2 uShockOrigin;
uniform float uWarp;
uniform float uChroma;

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
    p = rot * p * 2.04;
    amp *= 0.5;
  }
  return v;
}

vec3 sampleObsidianStage(vec2 uv, float t) {
  float aspect = uResolution.x / uResolution.y;
  vec2 p = uv * vec2(aspect, 1.0);
  vec2 lPos = vec2(uLightPos.x, 1.0 - uLightPos.y);
  vec2 toLight = (uv - lPos) * vec2(aspect, 1.0);
  float lightDist = length(toLight) + 0.0001;

  // Flowing 3D plasma aurora on deep obsidian stage (#050B16)
  float flow = fbm(p * 1.45 + vec2(t * 0.07, -t * 0.05));
  float breathe = 1.0 + 0.08 * sin(t * 0.9);
  float keyGlow = exp(-lightDist * lightDist * (1.75 / breathe));

  vec3 col = uBaseColor;
  col += uPrimaryColor * keyGlow * (0.28 + 0.24 * flow);
  col += uSecondaryColor * smoothstep(0.25, 0.88, flow) * keyGlow * 0.22;

  // Subtle corner cyan counter-glow matching QuizGen theme
  float cornerDist = length((uv - vec2(0.86, 0.16)) * vec2(aspect, 1.0));
  col += vec3(0.133, 0.827, 0.933) * exp(-cornerDist * cornerDist * 2.4) * 0.14;

  // Moving Volumetric 3D Light Cones radiating from uLightPos
  if (uRayIntensity > 0.01) {
    float ang = atan(toLight.y, toLight.x);
    float rays = smoothstep(0.35, 0.94, valueNoise(vec2(ang * 7.0 + t * 0.3, lightDist * 1.5 - t * 0.4)));
    col += mix(uPrimaryColor, uSecondaryColor, 0.55) * rays * exp(-lightDist * 1.1) * uRayIntensity * 0.28;
  }

  // Continuously drifting architectural coordinate grid (never static)
  vec2 gridDrift = uv + vec2(t * 0.008, t * 0.005);
  vec2 gridFrac = fract(gridDrift * vec2(30.0, 16.875));
  float lineX = smoothstep(0.025, 0.0, min(gridFrac.x, 1.0 - gridFrac.x));
  float lineY = smoothstep(0.025, 0.0, min(gridFrac.y, 1.0 - gridFrac.y));
  float gridMask = max(lineX, lineY) * smoothstep(1.0, 0.15, length((uv - 0.5) * vec2(1.25, 1.0)));
  col += vec3(0.58, 0.64, 0.72) * gridMask * 0.075;

  // Z-Warp streaks on scene whip zoom
  if (uWarp > 0.01) {
    vec2 cen = uv - 0.5;
    float wAng = atan(cen.y, cen.x * aspect);
    float wRad = length(vec2(cen.x * aspect, cen.y));
    float streak = smoothstep(0.68, 0.98, valueNoise(vec2(wAng * 22.0, wRad * 4.0 - t * 11.0)));
    col += mix(vec3(0.133, 0.827, 0.933), uPrimaryColor, 0.4) * streak * smoothstep(0.1, 0.8, wRad) * uWarp * 0.55;
  }

  return col;
}

void main() {
  vec2 uv = vUv;
  float aspect = uResolution.x / uResolution.y;

  vec2 origin = vec2(uShockOrigin.x, 1.0 - uShockOrigin.y);
  vec2 toUv = uv - origin;
  vec2 corr = vec2(toUv.x * aspect, toUv.y);
  float r = length(corr) + 0.0001;
  vec2 dir = toUv / r;

  float shockRadius = uShockwave * 1.25;
  float band = exp(-pow((r - shockRadius) * 14.0, 2.0)) * sin((1.0 - uShockwave) * 3.14159);
  float chromaShift = band * 0.012 + uWarp * 0.008 + uChroma * 0.016;

  float cr = sampleObsidianStage(uv + dir * chromaShift, uTime).r;
  float cg = sampleObsidianStage(uv + dir * (chromaShift * 0.35), uTime).g;
  float cb = sampleObsidianStage(uv - dir * chromaShift, uTime).b;
  vec3 col = vec3(cr, cg, cb);

  // Luminous shockwave ripple
  col += mix(vec3(0.133, 0.827, 0.933), uSecondaryColor, 0.4) * max(0.0, band) * 0.48;

  // Cinematic edge vignette + subtle film grain
  float vig = smoothstep(0.35, 1.28, length((uv - 0.5) * vec2(1.2, 1.0)));
  col *= mix(1.0, 0.36, vig);
  float grain = (hash21(gl_FragCoord.xy + fract(uTime * 17.3) * 97.0) - 0.5) * 0.015;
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
      ctx.fillStyle = params.baseHex || '#050B16';
      ctx.fillRect(0, 0, width, height);

      const g = ctx.createRadialGradient(
        width * params.lightX,
        height * params.lightY,
        10,
        width * params.lightX,
        height * params.lightY,
        width * 0.65
      );
      g.addColorStop(0, `${params.primaryHex}44`);
      g.addColorStop(0.55, `${params.secondaryHex}20`);
      g.addColorStop(1, 'transparent');
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, width, height);
    },
    dispose: () => {},
  };
}

/**
 * Compiles GPU WebGL Obsidian Linear shader with moving 3D key-light,
 * drifting coordinate grid, volumetric light cones, RGB split, and Z-warp.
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
  const uLightPos = gl.getUniformLocation(program, 'uLightPos');
  const uRayIntensity = gl.getUniformLocation(program, 'uRayIntensity');
  const uCaustic = gl.getUniformLocation(program, 'uCaustic');
  const uShockwave = gl.getUniformLocation(program, 'uShockwave');
  const uShockOrigin = gl.getUniformLocation(program, 'uShockOrigin');
  const uWarp = gl.getUniformLocation(program, 'uWarp');
  const uChroma = gl.getUniformLocation(program, 'uChroma');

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
      webgl.uniform2f(uLightPos, params.lightX, params.lightY);
      webgl.uniform1f(uRayIntensity, params.rayIntensity);
      webgl.uniform1f(uCaustic, params.caustic);
      webgl.uniform1f(uShockwave, params.shockwave);
      webgl.uniform2f(uShockOrigin, params.shockOriginX, params.shockOriginY);
      webgl.uniform1f(uWarp, params.warp);
      webgl.uniform1f(uChroma, params.chroma);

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
