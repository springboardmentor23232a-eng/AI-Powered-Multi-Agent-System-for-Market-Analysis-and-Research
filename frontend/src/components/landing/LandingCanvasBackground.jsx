import React, { useEffect, useRef } from 'react';

/**
 * LandingCanvasBackground
 * Adaptive HTML5 Canvas ambient field with drifting financial constellation points,
 * subtle depth connections, and cursor-reactive radial illumination.
 * Automatically scales down particle count on mobile and pauses cleanly on reduced motion.
 */
export default function LandingCanvasBackground({ reducedMotion = false }) {
  const canvasRef = useRef(null);
  const pointerRef = useRef({ x: -9999, y: -9999, active: false });

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return undefined;
    const ctx = canvas.getContext('2d');
    if (!ctx) return undefined;

    const isTouch = window.matchMedia('(pointer: coarse)').matches;
    let width = window.innerWidth;
    let height = window.innerHeight;
    let dpr = Math.min(window.devicePixelRatio || 1, 2);

    const resize = () => {
      width = window.innerWidth;
      height = window.innerHeight;
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };
    resize();

    const targetCount = width < 768 ? 26 : width < 1200 ? 44 : 64;
    const particles = Array.from({ length: targetCount }, (_, idx) => ({
      x: ((idx * 197.3) % width),
      y: ((idx * 313.7) % height),
      vx: ((idx % 5) - 2) * 0.11 + 0.04,
      vy: (((idx * 3) % 5) - 2) * 0.09 - 0.03,
      r: (idx % 3) * 0.65 + 1.0,
      hue: idx % 4 === 0 ? '34, 211, 238' : idx % 5 === 0 ? '139, 92, 246' : '59, 130, 246',
      alpha: 0.28 + (idx % 4) * 0.12,
    }));

    const drawStaticFrame = () => {
      ctx.clearRect(0, 0, width, height);
      for (let i = 0; i < particles.length; i += 1) {
        const p = particles[i];
        ctx.beginPath();
        ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
        ctx.fillStyle = `rgba(${p.hue}, ${p.alpha})`;
        ctx.fill();
      }
    };

    if (reducedMotion) {
      drawStaticFrame();
      window.addEventListener('resize', resize);
      return () => window.removeEventListener('resize', resize);
    }

    const onMove = (e) => {
      if (isTouch) return;
      pointerRef.current.x = e.clientX;
      pointerRef.current.y = e.clientY;
      pointerRef.current.active = true;
    };
    const onLeave = () => {
      pointerRef.current.active = false;
    };

    window.addEventListener('resize', resize);
    if (!isTouch) {
      window.addEventListener('mousemove', onMove, { passive: true });
      window.addEventListener('mouseleave', onLeave);
    }

    let rafId = null;
    const maxDist = width < 768 ? 95 : 135;

    const render = () => {
      ctx.clearRect(0, 0, width, height);

      // Subtle mouse-reactive ambient aura
      if (pointerRef.current.active && !isTouch) {
        const { x, y } = pointerRef.current;
        const grad = ctx.createRadialGradient(x, y, 0, x, y, 280);
        grad.addColorStop(0, 'rgba(37, 99, 235, 0.13)');
        grad.addColorStop(0.45, 'rgba(6, 182, 212, 0.06)');
        grad.addColorStop(1, 'rgba(5, 7, 12, 0)');
        ctx.fillStyle = grad;
        ctx.fillRect(Math.max(0, x - 280), Math.max(0, y - 280), 560, 560);
      }

      for (let i = 0; i < particles.length; i += 1) {
        const p = particles[i];
        p.x += p.vx;
        p.y += p.vy;

        if (p.x < -10) p.x = width + 10;
        if (p.x > width + 10) p.x = -10;
        if (p.y < -10) p.y = height + 10;
        if (p.y > height + 10) p.y = -10;

        // Gentle repulsion near pointer
        if (pointerRef.current.active && !isTouch) {
          const dx = p.x - pointerRef.current.x;
          const dy = p.y - pointerRef.current.y;
          const d2 = dx * dx + dy * dy;
          if (d2 < 22500 && d2 > 1) {
            const d = Math.sqrt(d2);
            p.x += (dx / d) * 0.45;
            p.y += (dy / d) * 0.45;
          }
        }

        ctx.beginPath();
        ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
        ctx.fillStyle = `rgba(${p.hue}, ${p.alpha})`;
        ctx.fill();

        for (let j = i + 1; j < particles.length; j += 1) {
          const q = particles[j];
          const dx = p.x - q.x;
          const dy = p.y - q.y;
          const dist = Math.hypot(dx, dy);
          if (dist < maxDist) {
            const lineAlpha = (1 - dist / maxDist) * 0.14;
            ctx.beginPath();
            ctx.moveTo(p.x, p.y);
            ctx.lineTo(q.x, q.y);
            ctx.strokeStyle = `rgba(56, 189, 248, ${lineAlpha.toFixed(3)})`;
            ctx.lineWidth = 0.7;
            ctx.stroke();
          }
        }
      }

      rafId = requestAnimationFrame(render);
    };

    rafId = requestAnimationFrame(render);
    return () => {
      window.removeEventListener('resize', resize);
      window.removeEventListener('mousemove', onMove);
      window.removeEventListener('mouseleave', onLeave);
      if (rafId) cancelAnimationFrame(rafId);
    };
  }, [reducedMotion]);

  return (
    <canvas
      ref={canvasRef}
      aria-hidden="true"
      className="pointer-events-none fixed inset-0 z-0 opacity-85"
    />
  );
}
