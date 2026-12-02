import React from 'react';

export type RasterMascotId = 'spring' | 'summer' | 'autumn' | 'winter';

interface MascotJointLayer {
  part: string;
  zIndex: number;
  origin: string;
  animClass: string;
  duration?: string;
  delay?: string;
}

interface RasterMascotRigConfig {
  aspectRatio: string;
  patrolClass: string;
  layers: MascotJointLayer[];
}

export const RASTER_MASCOT_RIGS: Record<RasterMascotId, RasterMascotRigConfig> = {
  spring: {
    aspectRatio: '301 / 360',
    patrolClass: 'mascot-patrol-walk',
    layers: [
      { part: 'tail', zIndex: 1, origin: '76% 69%', animClass: 'mascot-tail-sway', duration: '4.4s' },
      { part: 'left_leg', zIndex: 2, origin: '47% 81%', animClass: 'mascot-leg-step', duration: '2.6s', delay: '0s' },
      { part: 'right_leg', zIndex: 2, origin: '64% 79%', animClass: 'mascot-leg-step', duration: '2.6s', delay: '-1.3s' },
      { part: 'left_arm', zIndex: 3, origin: '29% 63%', animClass: 'mascot-arm-wave', duration: '4.6s' },
      { part: 'body', zIndex: 4, origin: '50% 68%', animClass: 'mascot-breathe', duration: '4.6s' },
      { part: 'right_arm', zIndex: 5, origin: '53% 69%', animClass: 'mascot-arm-front', duration: '3.6s' },
      { part: 'head', zIndex: 6, origin: '49% 52%', animClass: 'mascot-head-look', duration: '6.2s' },
    ],
  },
  summer: {
    aspectRatio: '308 / 360',
    patrolClass: 'mascot-patrol-walk',
    layers: [
      { part: 'left_leg', zIndex: 1, origin: '29% 87%', animClass: 'mascot-leg-step', duration: '2.6s', delay: '0s' },
      { part: 'right_leg', zIndex: 1, origin: '53% 87%', animClass: 'mascot-leg-step', duration: '2.6s', delay: '-1.3s' },
      { part: 'left_arm', zIndex: 2, origin: '15% 58%', animClass: 'mascot-arm-wave', duration: '4.8s' },
      { part: 'body', zIndex: 3, origin: '40% 70%', animClass: 'mascot-breathe', duration: '4.6s' },
      { part: 'head', zIndex: 4, origin: '39% 53%', animClass: 'mascot-head-look', duration: '6.0s' },
      { part: 'surfboard', zIndex: 5, origin: '68% 60%', animClass: 'mascot-prop-tilt', duration: '5.0s' },
    ],
  },
  autumn: {
    aspectRatio: '344 / 360',
    patrolClass: 'mascot-patrol-walk',
    layers: [
      { part: 'tail', zIndex: 1, origin: '32% 76%', animClass: 'mascot-tail-sway', duration: '5.0s' },
      { part: 'left_leg', zIndex: 2, origin: '44% 87%', animClass: 'mascot-leg-step', duration: '2.6s', delay: '0s' },
      { part: 'right_leg', zIndex: 2, origin: '65% 86%', animClass: 'mascot-leg-step', duration: '2.6s', delay: '-1.3s' },
      { part: 'maple_leaf', zIndex: 3, origin: '84% 62%', animClass: 'mascot-leaf-flutter', duration: '4.4s' },
      { part: 'body', zIndex: 4, origin: '52% 68%', animClass: 'mascot-breathe', duration: '4.8s' },
      { part: 'scarf_tail', zIndex: 5, origin: '36% 55%', animClass: 'mascot-scarf-sway', duration: '4.8s' },
      { part: 'books', zIndex: 6, origin: '48% 66%', animClass: 'mascot-prop-tilt', duration: '5.2s' },
      { part: 'head', zIndex: 7, origin: '54% 45%', animClass: 'mascot-head-look', duration: '6.4s' },
    ],
  },
  winter: {
    aspectRatio: '226 / 360',
    patrolClass: 'mascot-patrol-walk',
    layers: [
      { part: 'left_leg', zIndex: 1, origin: '31% 89%', animClass: 'mascot-leg-step', duration: '2.4s', delay: '0s' },
      { part: 'right_leg', zIndex: 1, origin: '66% 89%', animClass: 'mascot-leg-step', duration: '2.4s', delay: '-1.2s' },
      { part: 'body', zIndex: 3, origin: '52% 72%', animClass: 'mascot-breathe', duration: '4.6s' },
      { part: 'left_wing', zIndex: 4, origin: '22% 62%', animClass: 'mascot-wing-left', duration: '3.8s' },
      { part: 'snowflake', zIndex: 4, origin: '36% 69%', animClass: 'mascot-prop-tilt', duration: '5.2s' },
      { part: 'right_wing', zIndex: 5, origin: '71% 67%', animClass: 'mascot-wing-right', duration: '3.8s', delay: '-0.8s' },
      { part: 'head', zIndex: 6, origin: '50% 48%', animClass: 'mascot-head-look', duration: '5.8s' },
    ],
  },
};

interface MascotPartRigProps {
  mascotId: RasterMascotId;
}

/**
 * Render linh vật 3D tách lớp đa khớp: mỗi bộ phận xoay quanh khớp giải phẫu riêng
 * kết hợp nhịp đi bước chậm rãi liên tục.
 */
export const MascotPartRig: React.FC<MascotPartRigProps> = ({ mascotId }) => {
  const rig = RASTER_MASCOT_RIGS[mascotId];

  return (
    <div
      className="relative h-24 shrink-0 mascot-stride-bob drop-shadow-[0_6px_12px_rgba(15,23,42,0.14)]"
      style={{ aspectRatio: rig.aspectRatio }}
    >
      {rig.layers.map((layer) => (
        <img
          key={layer.part}
          src={`/themes/stickers/${mascotId}/${layer.part}.png`}
          alt=""
          draggable={false}
          className={`absolute inset-0 w-full h-full object-contain pointer-events-none select-none ${layer.animClass}`}
          style={{
            zIndex: layer.zIndex,
            transformOrigin: layer.origin,
            animationDuration: layer.duration,
            animationDelay: layer.delay,
          }}
        />
      ))}
    </div>
  );
};
