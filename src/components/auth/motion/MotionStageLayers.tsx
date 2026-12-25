import React, { forwardRef, useState } from 'react';
import { ActsPart1, SANS_FONT } from './ActsPart1';
import { ActsPart2 } from './ActsPart2';

export interface MotionStageLayersProps {
  accentColor: string;
  secondaryColor: string;
  brandLogoUrl?: string;
}

/**
 * Unified 1920x1080 6-Act Real-UI Linear Studio stage with 3-depth parallax,
 * SVG directional blur filter, 360° moving specular light variables, and shared cursor.
 */
export const MotionStageLayers = forwardRef<HTMLDivElement, MotionStageLayersProps>(
  ({ accentColor, secondaryColor, brandLogoUrl }, ref) => {
    const [logoFailed, setLogoFailed] = useState(false);
    const resolvedLogo =
      !logoFailed && brandLogoUrl && brandLogoUrl.trim() ? brandLogoUrl : '/logo.jpg';

    const primary = accentColor || '#008689';
    const secondary = secondaryColor || '#0EA5E9';

    return (
      <div
        ref={ref}
        data-motion="world-root"
        style={
          {
            position: 'absolute',
            inset: 0,
            perspective: '1600px',
            transformStyle: 'preserve-3d',
            fontFamily: SANS_FONT,
            pointerEvents: 'none',
            '--qg-primary': primary,
            '--qg-secondary': secondary,
            '--qg-rim-deg': '120deg',
            '--qg-shadow-x': '12px',
            '--qg-shadow-y': '22px',
            '--qg-dof-front': '8px',
            '--qg-dof-back': '5px',
          } as React.CSSProperties
        }
      >
        {/* SVG Directional Motion Blur Filter */}
        <svg width="0" height="0" style={{ position: 'absolute' }} aria-hidden="true">
          <defs>
            <filter id="qg-dir-blur" x="-15%" y="-15%" width="130%" height="130%">
              <feGaussianBlur data-motion="dir-blur" stdDeviation="0 0" />
            </filter>
          </defs>
        </svg>

        {/* Subtle Background Depth Parallax Rings */}
        <div
          data-motion="parallax-back"
          style={{
            position: 'absolute',
            inset: '-10%',
            filter: 'blur(var(--qg-dof-back))',
            opacity: 0.35,
          }}
        >
          <div
            style={{
              position: 'absolute',
              left: '8%',
              top: '14%',
              width: 320,
              height: 320,
              borderRadius: '50%',
              border: '1.5px solid rgba(34, 211, 238, 0.25)',
            }}
          />
          <div
            style={{
              position: 'absolute',
              right: '10%',
              bottom: '12%',
              width: 380,
              height: 380,
              borderRadius: 64,
              border: '1.5px solid rgba(129, 140, 248, 0.22)',
              transform: 'rotate(20deg)',
            }}
          />
        </div>

        {/* 6-Axis Camera Rig */}
        <div
          data-motion="camera-rig"
          style={{
            position: 'absolute',
            inset: 0,
            transformStyle: 'preserve-3d',
            filter: 'url(#qg-dir-blur)',
          }}
        >
          <ActsPart1 resolvedLogo={resolvedLogo} onLogoError={() => setLogoFailed(true)} />
          <ActsPart2 resolvedLogo={resolvedLogo} onLogoError={() => setLogoFailed(true)} />

          {/* Shared Interactive Cursor with Neon Click Ripple */}
          <div
            data-motion="cursor"
            style={{
              position: 'absolute',
              left: 0,
              top: 0,
              opacity: 0,
              zIndex: 60,
              transform: 'translate(-6px, -4px)',
            }}
          >
            <div
              data-motion="cursor-ripple"
              style={{
                position: 'absolute',
                left: -18,
                top: -18,
                width: 48,
                height: 48,
                borderRadius: '50%',
                border: '2.5px solid #22D3EE',
                boxShadow: '0 0 18px #22D3EE',
                opacity: 0,
              }}
            />
            <svg width="34" height="34" viewBox="0 0 24 24" fill="none">
              <path
                d="M4 3L19.5 11.2L12.6 13.4L9.8 20.2L4 3Z"
                fill="#FFFFFF"
                stroke="#008689"
                strokeWidth="1.8"
                strokeLinejoin="round"
              />
            </svg>
          </div>
        </div>

        {/* Foreground Subtle Light Bokeh Parallax Layer */}
        <div
          data-motion="parallax-front"
          style={{
            position: 'absolute',
            inset: '-12%',
            filter: 'blur(var(--qg-dof-front))',
            opacity: 0.24,
            pointerEvents: 'none',
          }}
        >
          <div
            style={{
              position: 'absolute',
              left: '6%',
              top: '12%',
              width: 90,
              height: 90,
              borderRadius: '50%',
              background: 'radial-gradient(circle, rgba(34,211,238,0.5), transparent 70%)',
            }}
          />
          <div
            style={{
              position: 'absolute',
              right: '7%',
              bottom: '14%',
              width: 110,
              height: 110,
              borderRadius: '50%',
              background: 'radial-gradient(circle, rgba(129,140,248,0.45), transparent 70%)',
            }}
          />
        </div>
      </div>
    );
  }
);

MotionStageLayers.displayName = 'MotionStageLayers';
