import React, { useEffect, useRef } from 'react';
import {
  AUTH_INTRO_HOLD_TIME,
  AUTH_INTRO_SKIP_MS,
  AUTH_INTRO_TOTAL_TIME,
  buildLogoCanvas,
  buildTitleCanvas,
  createIntroProgram,
  createPlaceholderTexture,
  createTextureFromCanvas,
} from './authIntroShader';

export const AUTH_INTRO_SEEN_KEY = 'qg_intro_seen';
const READY_HOLD_SAFETY_CAP_S = 4.5;

export function markAuthIntroSeen(): void {
  try {
    sessionStorage.setItem(AUTH_INTRO_SEEN_KEY, '1');
  } catch {
    // Ignore storage quota/privacy restrictions
  }
}

export function shouldShowAuthIntro(): boolean {
  if (typeof window === 'undefined') return false;
  try {
    if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) {
      return false;
    }
    return sessionStorage.getItem(AUTH_INTRO_SEEN_KEY) !== '1';
  } catch {
    return false;
  }
}

interface AuthIntroWaterOverlayProps {
  isTargetReady: boolean;
  onFinish: () => void;
}

export const AuthIntroWaterOverlay: React.FC<AuthIntroWaterOverlayProps> = ({
  isTargetReady,
  onFinish,
}) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const isReadyRef = useRef(isTargetReady);
  const onFinishRef = useRef(onFinish);

  useEffect(() => {
    isReadyRef.current = isTargetReady;
  }, [isTargetReady]);

  useEffect(() => {
    onFinishRef.current = onFinish;
  }, [onFinish]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) {
      markAuthIntroSeen();
      onFinishRef.current();
      return;
    }

    const gl = canvas.getContext('webgl', {
      alpha: true,
      antialias: true,
      premultipliedAlpha: true,
      preserveDrawingBuffer: false,
    });

    if (!gl) {
      markAuthIntroSeen();
      onFinishRef.current();
      return;
    }

    let disposed = false;
    let rafId = 0;
    let program: WebGLProgram | null = null;
    let shaders: WebGLShader[] = [];
    let quadBuffer: WebGLBuffer | null = null;
    let texTitle: WebGLTexture | null = null;
    let texLogo: WebGLTexture | null = null;
    let logoImg: HTMLImageElement | null = null;
    let skipStartTs: number | null = null;

    const complete = () => {
      if (disposed) return;
      disposed = true;
      markAuthIntroSeen();
      onFinishRef.current();
    };

    try {
      const compiled = createIntroProgram(gl);
      program = compiled.program;
      shaders = compiled.shaders;
      gl.useProgram(program);

      quadBuffer = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, quadBuffer);
      gl.bufferData(
        gl.ARRAY_BUFFER,
        new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]),
        gl.STATIC_DRAW
      );
      const aPos = gl.getAttribLocation(program, 'aPos');
      gl.enableVertexAttribArray(aPos);
      gl.vertexAttribPointer(aPos, 2, gl.FLOAT, false, 0, 0);

      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, 1);
      texTitle = createTextureFromCanvas(gl, buildTitleCanvas());
      texLogo = createPlaceholderTexture(gl);

      const uTime = gl.getUniformLocation(program, 'uTime');
      const uAspect = gl.getUniformLocation(program, 'uAspect');
      const uFadeOut = gl.getUniformLocation(program, 'uFadeOut');
      const uLogoTex = gl.getUniformLocation(program, 'uLogoTex');
      const uTitleTex = gl.getUniformLocation(program, 'uTitleTex');

      logoImg = new Image();
      logoImg.decoding = 'async';
      logoImg.onload = () => {
        if (disposed || !logoImg) return;
        const nextTex = createTextureFromCanvas(gl, buildLogoCanvas(logoImg));
        if (nextTex) {
          if (texLogo) gl.deleteTexture(texLogo);
          texLogo = nextTex;
        }
      };
      logoImg.src = '/favicon.png';

      const resize = () => {
        const dpr = Math.min(window.devicePixelRatio || 1, 2);
        const w = Math.max(1, Math.floor(window.innerWidth * dpr));
        const h = Math.max(1, Math.floor(window.innerHeight * dpr));
        if (canvas.width !== w || canvas.height !== h) {
          canvas.width = w;
          canvas.height = h;
        }
        gl.viewport(0, 0, canvas.width, canvas.height);
      };
      resize();

      const triggerSkip = () => {
        if (skipStartTs === null) {
          skipStartTs = performance.now();
        }
      };

      window.addEventListener('resize', resize);
      window.addEventListener('pointerdown', triggerSkip, { passive: true });
      window.addEventListener('keydown', triggerSkip);

      const originTs = performance.now();
      let lastTs = originTs;
      let simTime = 0;

      const renderFrame = (now: number) => {
        if (disposed) return;

        const dt = Math.min(0.05, Math.max(0, (now - lastTs) / 1000));
        lastTs = now;
        const elapsedS = (now - originTs) / 1000;

        if (!isReadyRef.current && simTime >= AUTH_INTRO_HOLD_TIME && elapsedS < READY_HOLD_SAFETY_CAP_S) {
          simTime = AUTH_INTRO_HOLD_TIME;
        } else {
          simTime += dt;
        }

        let fadeOut = 1;
        if (skipStartTs !== null) {
          fadeOut = Math.max(0, 1 - (now - skipStartTs) / AUTH_INTRO_SKIP_MS);
          if (fadeOut <= 0) {
            complete();
            return;
          }
        }

        if (simTime >= AUTH_INTRO_TOTAL_TIME) {
          complete();
          return;
        }

        const aspect = canvas.width / Math.max(1, canvas.height);
        gl.clearColor(0, 0, 0, 0);
        gl.clear(gl.COLOR_BUFFER_BIT);
        gl.uniform1f(uTime, simTime);
        gl.uniform1f(uAspect, aspect);
        gl.uniform1f(uFadeOut, fadeOut);

        gl.activeTexture(gl.TEXTURE0);
        gl.bindTexture(gl.TEXTURE_2D, texLogo);
        gl.uniform1i(uLogoTex, 0);

        gl.activeTexture(gl.TEXTURE1);
        gl.bindTexture(gl.TEXTURE_2D, texTitle);
        gl.uniform1i(uTitleTex, 1);

        gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
        rafId = window.requestAnimationFrame(renderFrame);
      };

      rafId = window.requestAnimationFrame(renderFrame);

      return () => {
        disposed = true;
        window.cancelAnimationFrame(rafId);
        window.removeEventListener('resize', resize);
        window.removeEventListener('pointerdown', triggerSkip);
        window.removeEventListener('keydown', triggerSkip);
        if (logoImg) {
          logoImg.onload = null;
          logoImg = null;
        }
        if (texLogo) gl.deleteTexture(texLogo);
        if (texTitle) gl.deleteTexture(texTitle);
        if (quadBuffer) gl.deleteBuffer(quadBuffer);
        if (program) gl.deleteProgram(program);
        for (const shader of shaders) {
          gl.deleteShader(shader);
        }
        gl.getExtension('WEBGL_lose_context')?.loseContext();
        canvas.width = 0;
        canvas.height = 0;
      };
    } catch {
      complete();
      return () => {
        disposed = true;
        if (rafId) window.cancelAnimationFrame(rafId);
        gl.getExtension('WEBGL_lose_context')?.loseContext();
      };
    }
  }, []);

  return (
    <div
      aria-hidden="true"
      className="fixed inset-0 z-[300] overflow-hidden select-none cursor-pointer"
    >
      <canvas ref={canvasRef} className="block w-full h-full" />
    </div>
  );
};
