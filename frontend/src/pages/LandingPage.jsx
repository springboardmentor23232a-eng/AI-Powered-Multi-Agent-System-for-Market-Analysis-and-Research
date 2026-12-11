import React, { useEffect, useRef, useState, useCallback } from 'react';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import Lenis from 'lenis';
import LandingCanvasBackground from '../components/landing/LandingCanvasBackground';
import LandingCursor from '../components/landing/LandingCursor';
import LandingNavbar from '../components/landing/LandingNavbar';
import HeroSection from '../components/landing/HeroSection';
import PlatformEcosystemSection from '../components/landing/PlatformEcosystemSection';
import WorkflowAndAgentMesh from '../components/landing/WorkflowAndAgentMesh';
import VisualizationAndReportsSection from '../components/landing/VisualizationAndReportsSection';
import TechAndConversionSection from '../components/landing/TechAndConversionSection';

gsap.registerPlugin(ScrollTrigger);

export default function LandingPage() {
  const rootRef = useRef(null);
  const lenisRef = useRef(null);
  const [reducedMotion, setReducedMotion] = useState(() =>
    typeof window !== 'undefined'
      ? window.matchMedia('(prefers-reduced-motion: reduce)').matches
      : false
  );

  // Track prefers-reduced-motion dynamically
  useEffect(() => {
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)');
    const onChange = (e) => setReducedMotion(e.matches);
    mq.addEventListener('change', onChange);
    return () => mq.removeEventListener('change', onChange);
  }, []);

  // Initialize Lenis Smooth Scroll + GSAP ScrollTrigger choreography
  useEffect(() => {
    if (reducedMotion) return undefined;

    const lenis = new Lenis({
      duration: 1.05,
      easing: (t) => Math.min(1, 1.001 - Math.pow(2, -10 * t)),
      smoothWheel: true,
    });
    lenisRef.current = lenis;

    lenis.on('scroll', ScrollTrigger.update);

    const tick = (time) => {
      lenis.raf(time * 1000);
    };
    gsap.ticker.add(tick);
    gsap.ticker.lagSmoothing(0);

    const ctx = gsap.context(() => {
      gsap.from('.hero-reveal-word', {
        y: 26,
        opacity: 0,
        duration: 0.7,
        stagger: 0.06,
        ease: 'power3.out',
        clearProps: 'transform,opacity',
      });

      gsap.from('.hero-fade-up', {
        y: 18,
        opacity: 0,
        duration: 0.65,
        stagger: 0.1,
        delay: 0.2,
        ease: 'power2.out',
        clearProps: 'transform,opacity',
      });

      gsap.utils.toArray('.scroll-reveal').forEach((el) => {
        gsap.from(el, {
          y: 28,
          opacity: 0,
          duration: 0.65,
          ease: 'power2.out',
          clearProps: 'transform,opacity',
          scrollTrigger: {
            trigger: el,
            start: 'top 86%',
            once: true,
          },
        });
      });
    }, rootRef);

    return () => {
      ctx.revert();
      gsap.ticker.remove(tick);
      lenis.destroy();
      lenisRef.current = null;
    };
  }, [reducedMotion]);

  const handleScrollTo = useCallback((selector) => {
    const target = document.querySelector(selector);
    if (!target) return;
    if (lenisRef.current) {
      lenisRef.current.scrollTo(target, { offset: -68 });
    } else {
      target.scrollIntoView({ behavior: 'auto', block: 'start' });
    }
  }, []);

  return (
    <div
      ref={rootRef}
      className="min-h-screen bg-[#05070C] text-slate-100 overflow-x-clip relative selection:bg-cyan-500/30 selection:text-cyan-100"
    >
      <LandingCanvasBackground reducedMotion={reducedMotion} />
      <LandingCursor reducedMotion={reducedMotion} />
      <LandingNavbar onScrollTo={handleScrollTo} />

      <main className="relative z-10">
        <HeroSection onExplore={handleScrollTo} reducedMotion={reducedMotion} />
        <PlatformEcosystemSection />
        <WorkflowAndAgentMesh />
        <VisualizationAndReportsSection />
        <TechAndConversionSection onExplore={handleScrollTo} />
      </main>
    </div>
  );
}
