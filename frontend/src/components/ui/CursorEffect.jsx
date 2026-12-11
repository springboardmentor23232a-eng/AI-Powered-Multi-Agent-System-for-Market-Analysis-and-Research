import React, { useEffect, useRef, useState } from 'react';

/**
 * Subtle, restrained custom cursor indicator for desktop pointers.
 * - Preserves the native system cursor.
 * - Automatically disables on touch devices and when prefers-reduced-motion is enabled.
 */
export default function CursorEffect() {
  const ringRef = useRef(null);
  const [enabled, setEnabled] = useState(false);
  const [hovering, setHovering] = useState(false);
  const [clicking, setClicking] = useState(false);

  useEffect(() => {
    const coarsePointer = window.matchMedia('(pointer: coarse)').matches;
    const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (coarsePointer || reducedMotion) return;

    setEnabled(true);
    let rafId = null;
    let targetX = -100;
    let targetY = -100;
    let currentX = -100;
    let currentY = -100;

    const tick = () => {
      currentX += (targetX - currentX) * 0.28;
      currentY += (targetY - currentY) * 0.28;
      if (ringRef.current) {
        ringRef.current.style.transform = `translate3d(${currentX}px, ${currentY}px, 0)`;
      }
      rafId = requestAnimationFrame(tick);
    };

    const onMove = (e) => {
      targetX = e.clientX;
      targetY = e.clientY;
      const interactive = e.target?.closest?.(
        'a, button, input, select, textarea, [role="button"], [tabindex]:not([tabindex="-1"])'
      );
      setHovering(Boolean(interactive));
    };

    const onDown = () => setClicking(true);
    const onUp = () => setClicking(false);

    window.addEventListener('mousemove', onMove, { passive: true });
    window.addEventListener('mousedown', onDown, { passive: true });
    window.addEventListener('mouseup', onUp, { passive: true });
    rafId = requestAnimationFrame(tick);

    return () => {
      window.removeEventListener('mousemove', onMove);
      window.removeEventListener('mousedown', onDown);
      window.removeEventListener('mouseup', onUp);
      if (rafId) cancelAnimationFrame(rafId);
    };
  }, []);

  if (!enabled) return null;

  return (
    <div
      ref={ringRef}
      aria-hidden="true"
      className="pointer-events-none fixed left-0 top-0 z-[9999] -ml-3 -mt-3 transition-[width,height,border-color,opacity] duration-150"
      style={{
        width: clicking ? '18px' : hovering ? '28px' : '22px',
        height: clicking ? '18px' : hovering ? '28px' : '22px',
        borderRadius: '9999px',
        border: hovering
          ? '1.5px solid rgba(37, 99, 235, 0.7)'
          : '1px solid rgba(37, 99, 235, 0.35)',
        backgroundColor: clicking ? 'rgba(37, 99, 235, 0.12)' : 'transparent',
      }}
    />
  );
}
