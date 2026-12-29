import React from 'react';

/**
 * FinCrew Brand Logo
 * Original dark-navy and lime-green fintech emblem featuring ascending
 * quantitative bars and an upward breakout growth trajectory, paired with
 * the FinCrew wordmark.
 */
export default function FinCrewLogo({ size = 'md', className = '', variant = 'default' }) {
  const isLarge = size === 'lg';
  const isSmall = size === 'sm';

  const emblemBox = isLarge
    ? 'w-10 h-10'
    : isSmall
    ? 'w-7 h-7'
    : variant === 'bars'
    ? 'w-8 h-8'
    : 'w-9 h-9';

  const textSize = isLarge
    ? 'text-2xl'
    : isSmall
    ? 'text-lg'
    : 'text-xl sm:text-[22px]';

  return (
    <div className={`inline-flex items-center gap-2.5 select-none ${className}`}>
      <svg
        viewBox="0 0 36 36"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        className={`${emblemBox} shrink-0 drop-shadow-xs`}
        aria-hidden="true"
      >
        {/* Dark Navy Rounded Squircle Frame */}
        <rect x="1" y="1" width="34" height="34" rx="10" fill="#0F172A" />
        <rect
          x="1.5"
          y="1.5"
          width="33"
          height="33"
          rx="9.5"
          stroke="#1E293B"
          strokeWidth="1"
        />

        {/* Ascending Analytical Bars */}
        <rect x="8.5" y="21" width="3.5" height="7" rx="1.2" fill="#334155" />
        <rect x="14.5" y="17" width="3.5" height="11" rx="1.2" fill="#475569" />
        <rect x="20.5" y="13" width="3.5" height="15" rx="1.2" fill="#C5F500" fillOpacity="0.28" />

        {/* Dynamic Lime-Green Upward Growth Trajectory & Arrowhead */}
        <path
          d="M8.5 18.5L15 13L19.5 16L27.5 8"
          stroke="#C5F500"
          strokeWidth="2.6"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <path
          d="M22.5 8H27.5V13"
          stroke="#C5F500"
          strokeWidth="2.6"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>

      <span className={`${textSize} font-black tracking-tight text-[#111318]`}>
        FinCrew
      </span>
    </div>
  );
}
