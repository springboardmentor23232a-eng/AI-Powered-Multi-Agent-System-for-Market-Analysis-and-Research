import React, { useEffect, useRef, useState } from 'react';

/**
 * LandingCursor
 * Desktop-only precision cursor system:
 * 1. Crisp center dot + smooth trailing ring via requestAnimationFrame
 * 2. Pooled glowing particle trail (fixed 10 nodes, zero DOM thrashing)
 * 3. Magnetic pull on [data-magnetic] CTAs
 * 4. Context label pill (e.g. "EXPLORE") on [data-cursor-label] elements
 * 5. Automatically disabled on coarse pointers and prefers-reduced-motion
 */
export default function LandingCursor({ reducedMotion = false }) {
  const dotRef = useRef(null);
  const ringRef = useRef(null);
  const trailRefs = useRef([]);
  const [isDesktopPointer] = useState(() =>
    typeof window !== 'undefined' ? !window.matchMedia('(pointer: coarse)').matches : false
  );
  const active = isDesktopPointer && !reducedMotion;
  const [hoverType, setHoverType] = useState('default'); // 'default' | 'interactive' | 'label'
  const [cursorLabel, setCursorLabel] = useState('');

  useEffect(() => {
    if (!active) return undefined;

    let rafId = null;
    let mx = -200;
    let my = -200;
    let rx = -200;
    let ry = -200;
    let currentMagneticEl = null;

    const trail = Array.from({ length: 8 }, () => ({ x: -200, y: -200 }));

    const onMove = (e) => {
      mx = e.clientX;
      my = e.clientY;

      const labelTarget = e.target?.closest?.('[data-cursor-label]');
      const interactive = e.target?.closest?.('a, button, [role="button"], [data-magnetic]');

      if (labelTarget) {
        const lbl = labelTarget.getAttribute('data-cursor-label') || 'EXPLORE';
        setHoverType('label');
        setCursorLabel(lbl);
      } else if (interactive) {
        setHoverType('interactive');
        setCursorLabel('');
      } else {
        setHoverType('default');
        setCursorLabel('');
      }

      // Subtle magnetic pull on CTA buttons
      const mag = e.target?.closest?.('[data-magnetic]');
      if (currentMagneticEl && currentMagneticEl !== mag) {
        currentMagneticEl.style.transform = '';
      }
      currentMagneticEl = mag || null;
      if (mag) {
        const rect = mag.getBoundingClientRect();
        const relX = (e.clientX - (rect.left + rect.width / 2)) * 0.18;
        const relY = (e.clientY - (rect.top + rect.height / 2)) * 0.22;
        mag.style.transform = `translate3d(${relX.toFixed(1)}px, ${relY.toFixed(1)}px, 0)`;
      }
    };

    const tick = () => {
      rx += (mx - rx) * 0.2;
      ry += (my - ry) * 0.2;

      if (dotRef.current) {
        dotRef.current.style.transform = `translate3d(${mx}px, ${my}px, 0)`;
      }
      if (ringRef.current) {
        ringRef.current.style.transform = `translate3d(${rx}px, ${ry}px, 0)`;
      }

      let prevX = mx;
      let prevY = my;
      for (let i = 0; i < trail.length; i += 1) {
        trail[i].x += (prevX - trail[i].x) * (0.42 - i * 0.03);
        trail[i].y += (prevY - trail[i].y) * (0.42 - i * 0.03);
        prevX = trail[i].x;
        prevY = trail[i].y;
        const node = trailRefs.current[i];
        if (node) {
          node.style.transform = `translate3d(${trail[i].x}px, ${trail[i].y}px, 0)`;
        }
      }

      rafId = requestAnimationFrame(tick);
    };

    window.addEventListener('mousemove', onMove, { passive: true });
    rafId = requestAnimationFrame(tick);

    return () => {
      window.removeEventListener('mousemove', onMove);
      if (currentMagneticEl) currentMagneticEl.style.transform = '';
      if (rafId) cancelAnimationFrame(rafId);
    };
  }, [active]);

  if (!active) return null;

  return (
    <div aria-hidden="true" className="pointer-events-none fixed inset-0 z-[9999]">
      {/* Pooled particle trail */}
      {Array.from({ length: 8 }).map((_, idx) => (
        <span
          key={idx}
          ref={(el) => {
            trailRefs.current[idx] = el;
          }}
          className="fixed left-0 top-0 -ml-1 -mt-1 h-1.5 w-1.5 rounded-full bg-cyan-400"
          style={{
            opacity: (8 - idx) * 0.045,
            transform: 'translate3d(-200px, -200px, 0)',
          }}
        />
      ))}

      {/* Smooth trailing cursor ring / context badge */}
      <div
        ref={ringRef}
        className={`fixed left-0 top-0 flex items-center justify-center rounded-full border transition-[width,height,margin,background-color,border-color] duration-150 ${
          hoverType === 'label'
            ? '-ml-12 -mt-5 h-10 w-24 px-3 bg-cyan-500/20 border-cyan-300/70 backdrop-blur-md shadow-[0_0_24px_rgba(34,211,238,0.35)]'
            : hoverType === 'interactive'
            ? '-ml-5 -mt-5 h-10 w-10 border-cyan-400/80 bg-blue-500/10 shadow-[0_0_20px_rgba(59,130,246,0.35)]'
            : '-ml-4 -mt-4 h-8 w-8 border-cyan-400/45 bg-transparent'
        }`}
        style={{ transform: 'translate3d(-200px, -200px, 0)' }}
      >
        {hoverType === 'label' && cursorLabel && (
          <span className="text-[10px] font-mono font-bold tracking-[0.16em] text-cyan-200 uppercase">
            {cursorLabel}
          </span>
        )}
      </div>

      {/* Center dot */}
      <div
        ref={dotRef}
        className="fixed left-0 top-0 -ml-1 -mt-1 h-2 w-2 rounded-full bg-cyan-300 shadow-[0_0_12px_rgba(34,211,238,0.9)]"
        style={{ transform: 'translate3d(-200px, -200px, 0)' }}
      />
    </div>
  );
}
