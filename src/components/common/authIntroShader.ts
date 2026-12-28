// WebGL1 shader and texture helpers for the 1.55s "Pha Lê Sáng" pre-login intro.

export const AUTH_INTRO_HOLD_TIME = 0.78;
export const AUTH_INTRO_TOTAL_TIME = 1.55;
export const AUTH_INTRO_SKIP_MS = 180;

export const AUTH_INTRO_VERT_SRC = `
attribute vec2 aPos;
varying vec2 vUv;
void main() {
  vUv = aPos * 0.5 + 0.5;
  gl_Position = vec4(aPos, 0.0, 1.0);
}
`;

export const AUTH_INTRO_FRAG_SRC = `
precision highp float;
varying vec2 vUv;

uniform float uTime;
uniform float uAspect;
uniform float uFadeOut;
uniform sampler2D uLogoTex;
uniform sampler2D uTitleTex;

const float T_EMERGE_END = 0.36;
const float T_BURST_END  = 0.62;
const float T_IMPACT     = 0.80;

float easeOutCubic(float t) { float x = 1.0 - clamp(t, 0.0, 1.0); return 1.0 - x * x * x; }
float easeInCubic(float t) { float x = clamp(t, 0.0, 1.0); return x * x * x; }
float easeInOutCubic(float t) {
  float x = clamp(t, 0.0, 1.0);
  return x < 0.5 ? 4.0 * x * x * x : 1.0 - pow(-2.0 * x + 2.0, 3.0) * 0.5;
}
float easeOutBackSoft(float t) {
  float x = clamp(t, 0.0, 1.0);
  return 1.0 + 2.25 * pow(x - 1.0, 3.0) + 1.25 * pow(x - 1.0, 2.0);
}
float sdRoundBox(vec2 p, vec2 b, float r) {
  vec2 q = abs(p) - b + vec2(r);
  return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
}
float wavePacket(vec2 p, vec2 c, float dt, float amp, float freq, float speed, float width) {
  if (dt <= 0.0 || dt > 3.2) return 0.0;
  float r = length(p - c);
  float front = dt * speed;
  float env = exp(-pow((r - front) / width, 2.0));
  float env2 = 0.36 * exp(-pow((r - front * 0.72) / (width * 0.86), 2.0));
  return sin((r - front) * freq) * (env + env2) * exp(-dt * 1.9) / (1.0 + r * 2.1) * amp;
}
float totalWaterHeight(vec2 p) {
  float dt = uTime - T_IMPACT;
  return wavePacket(p, vec2(0.0), dt, 0.038, 28.0, 1.48, 0.165)
       + wavePacket(p, vec2(0.0), dt - 0.06, 0.015, 42.0, 1.18, 0.105);
}
vec2 rotateToMedallion(vec2 p, vec2 center, float rx, float ry, float scale) {
  vec2 q = (p - center) / scale;
  float z = q.x * sin(ry) * 0.42 - q.y * sin(rx) * 0.42;
  vec2 local = q * (2.0 / max(0.55, 2.0 - z));
  return vec2(local.x / max(0.45, abs(cos(ry))), local.y / max(0.45, abs(cos(rx))));
}

void main() {
  float scaleFit = min(1.0, uAspect / 0.72);
  vec2 p = (vUv - 0.5) * vec2(uAspect, 1.0);
  vec2 pm = p / max(0.55, scaleFit);
  float t = uTime;
  float dtImpact = max(0.0, t - T_IMPACT);
  float rad = length(p);

  float eps = 0.0045;
  float hC = totalWaterHeight(p);
  vec2 gradH = vec2(totalWaterHeight(p + vec2(eps, 0.0)) - hC, totalWaterHeight(p + vec2(0.0, eps)) - hC) / eps;
  float slopeMag = length(gradH);
  vec3 waterN = normalize(vec3(-gradH * 0.42, 1.0));
  vec3 keyDir = normalize(vec3(-0.46, 0.62, 0.86));
  vec3 rimDir = normalize(vec3(0.66, -0.42, 0.60));
  vec3 viewDir = vec3(0.0, 0.0, 1.0);

  vec3 col = mix(vec3(0.953, 0.969, 0.973), vec3(0.892, 0.942, 0.949), smoothstep(0.0, 1.15, rad));
  col += vec3(0.0, 0.56, 0.58) * exp(-rad * rad * 4.2) * 0.065;

  // Title refracted subtly on the water surface (scaled safely for portrait screens)
  vec2 refractOff = -gradH * 0.032;
  vec2 titleUvBase = (vUv - 0.5) * vec2(max(1.0, 1.12 / max(0.45, uAspect)), 1.0) + 0.5;
  vec4 tR = texture2D(uTitleTex, clamp(titleUvBase + refractOff * 1.08, 0.0, 1.0));
  vec4 tG = texture2D(uTitleTex, clamp(titleUvBase + refractOff * 0.95, 0.0, 1.0));
  vec4 tB = texture2D(uTitleTex, clamp(titleUvBase + refractOff * 0.84, 0.0, 1.0));
  float tAlpha = max(tG.a, max(tR.a, tB.a) * 0.48);
  col = mix(col, vec3(tR.r, tG.g, tB.b), tAlpha * smoothstep(0.10, 0.40, t) * (1.0 - smoothstep(0.14, 0.48, dtImpact)));

  // Delicate Beat-2 halo pulse (0.36 -> 0.74)
  float burstP = clamp((t - T_EMERGE_END) / 0.38, 0.0, 1.0);
  if (burstP > 0.0 && burstP < 1.0) {
    col += vec3(0.04, 0.64, 0.66) * exp(-pow((length(pm) - burstP * 0.72) / 0.042, 2.0)) * (1.0 - burstP) * 0.24;
  }

  // Soft sunlit wave shadow tint on the water layer
  col *= 1.0 - clamp(-gradH.y * 0.11 - gradH.x * 0.08, 0.0, 0.06);

  // Specular highlights (carried across the opening transparent wave edge)
  float settleFade = 1.0 - smoothstep(0.58, 0.75, dtImpact);
  float revealFront = max(0.0, (dtImpact - 0.02) * 1.48);
  float revealMask = dtImpact > 0.02 ? (1.0 - smoothstep(revealFront - 0.14, revealFront + 0.04, rad)) : 0.0;
  revealMask = max(revealMask, smoothstep(0.50, 0.74, dtImpact));
  float edgeLip = dtImpact > 0.02 ? exp(-pow((rad - revealFront) / 0.032, 2.0)) * exp(-dtImpact * 1.8) : 0.0;
  float waveVis = clamp(slopeMag * 3.0, 0.0, 1.0);
  vec3 specLight = (vec3(1.0) * pow(max(dot(waterN, normalize(keyDir + viewDir)), 0.0), 82.0) * 0.44 * waveVis
                  + vec3(0.10, 0.80, 0.78) * pow(max(dot(waterN, normalize(rimDir + viewDir)), 0.0), 50.0) * 0.20 * waveVis
                  + vec3(0.58, 0.96, 0.94) * edgeLip * 0.24) * settleFade;

  float medMask = 0.0;
  if (t < T_IMPACT + 0.18) {
    float medAlpha = 1.0, medScale = 1.0, medY = 0.092, rotX = 0.0, rotY = 0.0, hWater = 0.6;
    if (t < T_EMERGE_END) {
      float k = t / T_EMERGE_END, e = easeOutCubic(k);
      medAlpha = smoothstep(0.0, 0.72, k);
      medScale = mix(0.60, 0.90, e);
      rotY = mix(-0.18, -0.06, e); rotX = mix(0.12, 0.04, e); hWater = mix(0.85, 0.55, e);
    } else if (t < T_BURST_END) {
      float k = (t - T_EMERGE_END) / (T_BURST_END - T_EMERGE_END);
      medScale = mix(0.90, 1.11, easeOutBackSoft(k));
      rotY = mix(-0.06, 0.10, easeInOutCubic(k)); rotX = mix(0.04, -0.07, easeInOutCubic(k));
      hWater = mix(0.55, 0.72, sin(k * 3.14159));
    } else if (t < T_IMPACT) {
      float k = (t - T_BURST_END) / (T_IMPACT - T_BURST_END), e = easeInCubic(k);
      medScale = mix(1.11, 0.86, easeInOutCubic(k)); medY = mix(0.092, 0.004, e);
      rotY = mix(0.10, 0.0, easeOutCubic(k)); rotX = mix(-0.07, 0.0, easeOutCubic(k)); hWater = mix(0.55, 0.02, e);
    } else {
      float k = (t - T_IMPACT) / 0.18;
      medAlpha = 1.0 - smoothstep(0.0, 0.85, k); medScale = mix(0.86, 0.48, easeOutCubic(k));
      medY = 0.0; hWater = 0.0;
    }

    vec2 shPos = pm - vec2(0.025 * hWater, medY - 0.12 * hWater - 0.045);
    float shD = length(shPos / vec2(0.155 * medScale + 0.05 * hWater, 0.095 * medScale + 0.03 * hWater));
    col *= (1.0 - exp(-shD * shD * 2.0) * mix(0.24, 0.09, hWater) * medAlpha);

    vec2 qBack = rotateToMedallion(pm + vec2(sin(rotY), -sin(rotX)) * 0.018 * medScale, vec2(0.0, medY), rotX, rotY, medScale);
    float backMask = (1.0 - smoothstep(-0.002, 0.003, sdRoundBox(qBack, vec2(0.128), 0.040))) * medAlpha;
    col = mix(col, vec3(0.04, 0.48, 0.50), backMask * 0.86);
    medMask = max(medMask, backMask);

    vec2 q = rotateToMedallion(pm, vec2(0.0, medY), rotX, rotY, medScale);
    float dBox = sdRoundBox(q, vec2(0.128), 0.040);
    if (dBox < 0.008) {
      float faceMask = (1.0 - smoothstep(-0.0022, 0.0022, dBox)) * medAlpha;
      float rimT = clamp((dBox + 0.034) / 0.034, 0.0, 1.0);
      vec2 aq = abs(q) - vec2(0.088);
      vec2 g = (aq.x < 0.0 && aq.y < 0.0)
        ? ((aq.x > aq.y) ? vec2(sign(q.x), 0.0) : vec2(0.0, sign(q.y)))
        : normalize(max(aq, 0.0) + vec2(0.0001)) * sign(q);
      vec3 localN = normalize(vec3(-(g * rimT * rimT * 1.45 + q * 1.85), 1.0));
      vec3 N = normalize(vec3(localN.x + sin(rotY) * 0.52, localN.y - sin(rotX) * 0.52, localN.z));
      float fresnel = 0.06 + 0.94 * pow(1.0 - max(dot(N, viewDir), 0.0), 3.8);
      vec4 lG = texture2D(uLogoTex, clamp((q / 0.195) + 0.5 - N.xy * 0.013, 0.0, 1.0));
      vec3 glassBody = mix(mix(vec3(0.97, 0.995, 1.0), vec3(0.88, 0.965, 0.975), smoothstep(0.0, 0.14, length(q))), vec3(0.06, 0.66, 0.67), rimT * 0.25);
      float sweep = mix(-0.36, 0.36, clamp((t - 0.18) / 0.58, 0.0, 1.0));
      float glint = exp(-pow((q.x + q.y * 0.42 - sweep) / 0.042, 2.0)) * 0.38 * (1.0 - smoothstep(0.62, 0.80, t));
      vec3 crystal = mix(glassBody, lG.rgb, lG.a) * (0.90 + 0.16 * max(dot(N, keyDir), 0.0));
      crystal += vec3(1.0, 0.995, 0.98) * (pow(max(dot(N, normalize(keyDir + viewDir)), 0.0), 68.0) * 0.72 + glint);
      crystal += vec3(0.20, 0.92, 0.88) * (pow(max(dot(N, normalize(rimDir + viewDir)), 0.0), 42.0) * 0.42 + fresnel * 0.28);
      col = mix(col, crystal, faceMask);
      medMask = max(medMask, faceMask);
    }

    if (dtImpact > 0.0 && dtImpact < 0.22) {
      float spK = dtImpact / 0.22;
      specLight += vec3(0.9, 1.0, 1.0) * exp(-pow((length(pm) - spK * 0.22) / 0.016, 2.0)) * (1.0 - spK) * 0.45 * settleFade;
    }
  }

  col = mix(col, vec3(0.953, 0.969, 0.973), (1.0 - smoothstep(0.0, 0.34, t)) * 0.55);

  float baseAlpha = max(clamp(1.0 - revealMask, 0.0, 1.0), medMask);
  vec3 litWater = col + specLight;
  vec3 overlaySpec = specLight * (1.0 - baseAlpha);
  float specAlpha = clamp(max(overlaySpec.r, max(overlaySpec.g, overlaySpec.b)), 0.0, 1.0);
  float outAlpha = clamp(baseAlpha + specAlpha * (1.0 - baseAlpha), 0.0, 1.0) * uFadeOut;
  vec3 outRgb = (litWater * baseAlpha + overlaySpec) * uFadeOut;
  gl_FragColor = vec4(min(outRgb, vec3(outAlpha)), outAlpha);
}
`;

export function createIntroProgram(gl: WebGLRenderingContext): { program: WebGLProgram; shaders: WebGLShader[] } {
  const compile = (type: number, src: string): WebGLShader => {
    const shader = gl.createShader(type);
    if (!shader) throw new Error('Unable to create WebGL shader');
    gl.shaderSource(shader, src);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
      const log = gl.getShaderInfoLog(shader) || 'Shader compile error';
      gl.deleteShader(shader);
      throw new Error(log);
    }
    return shader;
  };
  const vert = compile(gl.VERTEX_SHADER, AUTH_INTRO_VERT_SRC);
  const frag = compile(gl.FRAGMENT_SHADER, AUTH_INTRO_FRAG_SRC);
  const program = gl.createProgram();
  if (!program) throw new Error('Unable to create WebGL program');
  gl.attachShader(program, vert);
  gl.attachShader(program, frag);
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
    const log = gl.getProgramInfoLog(program) || 'Program link error';
    gl.deleteProgram(program);
    gl.deleteShader(vert);
    gl.deleteShader(frag);
    throw new Error(log);
  }
  return { program, shaders: [vert, frag] };
}

function configureLinearTexture(gl: WebGLRenderingContext): WebGLTexture | null {
  const tex = gl.createTexture();
  if (!tex) return null;
  gl.bindTexture(gl.TEXTURE_2D, tex);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
  return tex;
}

export function createTextureFromCanvas(gl: WebGLRenderingContext, canvas: HTMLCanvasElement): WebGLTexture | null {
  const tex = configureLinearTexture(gl);
  if (tex) gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, canvas);
  return tex;
}

export function createPlaceholderTexture(gl: WebGLRenderingContext): WebGLTexture | null {
  const tex = configureLinearTexture(gl);
  if (tex) gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array([0, 0, 0, 0]));
  return tex;
}

export function buildTitleCanvas(): HTMLCanvasElement {
  const c = document.createElement('canvas');
  c.width = 1024; c.height = 512;
  const ctx = c.getContext('2d');
  if (ctx) {
    ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    const grad = ctx.createLinearGradient(340, 340, 684, 340);
    grad.addColorStop(0, '#005658'); grad.addColorStop(0.5, '#008689'); grad.addColorStop(1, '#0d9488');
    ctx.font = '800 66px system-ui, -apple-system, "Segoe UI", sans-serif';
    ctx.fillStyle = grad;
    ctx.fillText('QuizGen AI', 512, 344);
    ctx.font = '600 22px system-ui, -apple-system, "Segoe UI", sans-serif';
    ctx.fillStyle = '#33595c';
    ctx.fillText('Cổng Khảo thí & Ngân hàng Đề thi Học thuật', 512, 398);
  }
  return c;
}

export function buildLogoCanvas(img: HTMLImageElement): HTMLCanvasElement {
  const c = document.createElement('canvas');
  c.width = 512; c.height = 512;
  c.getContext('2d')?.drawImage(img, 48, 48, 416, 416);
  return c;
}
