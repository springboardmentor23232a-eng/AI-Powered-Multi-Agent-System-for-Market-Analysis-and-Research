import React, { useEffect, useState } from 'react';
import {
  BriefcaseBusiness,
  ChartCandlestick,
  ChartColumnIncreasing,
  ChartSpline,
  Cpu,
  Globe2,
  Landmark,
  Target,
  TrendingUp,
  TrendingUpDown,
} from 'lucide-react';
import { buildApiUrl, getAuthToken } from '../api/client';
import { getPresetAvatar } from '../constants/avatars';

const ICON_COMPONENTS = {
  trending_up: TrendingUp,
  candlestick: ChartCandlestick,
  bull_bear: TrendingUpDown,
  analytics: ChartColumnIncreasing,
  portfolio: BriefcaseBusiness,
  global: Globe2,
  trend_spline: ChartSpline,
  fintech: Cpu,
  strategy: Target,
  wealth: Landmark,
};

/**
 * Renders one of FinCrew's 10 finance & investment-themed circular icon avatars.
 */
export function PresetAvatarSvg({ preset, className = 'w-full h-full' }) {
  const IconComp = ICON_COMPONENTS[preset.icon] || TrendingUp;
  return (
    <div
      className={`rounded-full flex items-center justify-center border ${className}`}
      style={{
        backgroundColor: preset.bg,
        color: preset.fg,
        borderColor: preset.ring || 'rgba(255,255,255,0.15)',
      }}
      aria-label={preset.label}
      title={preset.label}
    >
      <IconComp className="w-[52%] h-[52%] stroke-[2.15]" />
    </div>
  );
}

/**
 * Renders the authenticated user's profile picture consistently across TopNav,
 * Account Overlay, and ProfileView.
 */
export default function UserAvatar({
  user,
  size = 'md',
  previewSrc = null,
  className = '',
}) {
  const [blobUrl, setBlobUrl] = useState(null);
  const [loadFailed, setLoadFailed] = useState(false);

  const sizeMap = {
    xs: 'w-7 h-7 text-[10px]',
    sm: 'w-9 h-9 text-xs',
    md: 'w-11 h-11 text-sm',
    lg: 'w-16 h-16 text-lg',
    xl: 'w-20 h-20 text-xl',
  };
  const dimClass = sizeMap[size] || sizeMap.md;

  useEffect(() => {
    setLoadFailed(false);
    if (previewSrc || user?.avatar_type !== 'uploaded' || !user?.avatar_url) {
      setBlobUrl(null);
      return undefined;
    }

    let active = true;
    let createdUrl = null;
    const token = getAuthToken();

    fetch(buildApiUrl(user.avatar_url), {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    })
      .then((res) => {
        if (!res.ok) throw new Error('Avatar fetch failed');
        return res.blob();
      })
      .then((blob) => {
        if (!active) return;
        createdUrl = URL.createObjectURL(blob);
        setBlobUrl(createdUrl);
      })
      .catch(() => {
        if (active) setLoadFailed(true);
      });

    return () => {
      active = false;
      if (createdUrl) URL.revokeObjectURL(createdUrl);
    };
  }, [previewSrc, user?.avatar_type, user?.avatar_url]);

  const activeImageSrc =
    previewSrc || (user?.avatar_type === 'uploaded' && !loadFailed ? blobUrl : null);

  if (activeImageSrc) {
    return (
      <div
        className={`${dimClass} rounded-full overflow-hidden border border-[#DCE7F6] bg-white shadow-xs shrink-0 flex items-center justify-center ${className}`}
      >
        <img
          src={activeImageSrc}
          alt={user?.full_name || 'Profile Picture'}
          className="w-full h-full object-cover"
          onError={() => setLoadFailed(true)}
        />
      </div>
    );
  }

  if (user?.avatar_type === 'preset' && user?.avatar_url) {
    const preset = getPresetAvatar(user.avatar_url);
    if (preset) {
      return (
        <div className={`${dimClass} rounded-full shrink-0 shadow-xs ${className}`}>
          <PresetAvatarSvg preset={preset} />
        </div>
      );
    }
  }

  const initial = user?.full_name
    ? user.full_name.trim().charAt(0).toUpperCase()
    : user?.email
    ? user.email.trim().charAt(0).toUpperCase()
    : 'U';

  return (
    <div
      className={`${dimClass} rounded-full bg-[#17191F] text-[#C5F500] font-black flex items-center justify-center border border-[#232731] shadow-xs shrink-0 select-none ${className}`}
    >
      <span>{initial}</span>
    </div>
  );
}
