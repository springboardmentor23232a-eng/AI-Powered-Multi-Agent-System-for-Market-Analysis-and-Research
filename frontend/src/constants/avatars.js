/**
 * FinCrew Finance-Themed Default Profile Avatars & Country Dial Codes
 */

export const COUNTRY_CODES = [
  { code: '+91', shortLabel: '🇮🇳 +91', label: '🇮🇳 +91 (India)' },
  { code: '+1', shortLabel: '🇺🇸 +1', label: '🇺🇸 +1 (US / Canada)' },
  { code: '+44', shortLabel: '🇬🇧 +44', label: '🇬🇧 +44 (UK)' },
  { code: '+971', shortLabel: '🇦🇪 +971', label: '🇦🇪 +971 (UAE)' },
  { code: '+65', shortLabel: '🇸🇬 +65', label: '🇸🇬 +65 (Singapore)' },
  { code: '+61', shortLabel: '🇦🇺 +61', label: '🇦🇺 +61 (Australia)' },
  { code: '+49', shortLabel: '🇩🇪 +49', label: '🇩🇪 +49 (Germany)' },
  { code: '+81', shortLabel: '🇯🇵 +81', label: '🇯🇵 +81 (Japan)' },
];

export const PRESET_AVATARS = [
  {
    id: 'avatar-01',
    label: 'Stock Market Growth Chart',
    icon: 'trending_up',
    bg: '#111318',
    fg: '#C5F500',
    ring: '#2A2F3D',
  },
  {
    id: 'avatar-02',
    label: 'Candlestick Trading Chart',
    icon: 'candlestick',
    bg: '#EEF4FF',
    fg: '#111827',
    ring: '#C7D7F5',
  },
  {
    id: 'avatar-03',
    label: 'Bull & Bear Market Emblem',
    icon: 'bull_bear',
    bg: '#0F172A',
    fg: '#C5F500',
    ring: '#1E293B',
  },
  {
    id: 'avatar-04',
    label: 'Financial Analytics',
    icon: 'analytics',
    bg: '#132A24',
    fg: '#C5F500',
    ring: '#1F463B',
  },
  {
    id: 'avatar-05',
    label: 'Investment Portfolio',
    icon: 'portfolio',
    bg: '#ECFDF5',
    fg: '#1F4631',
    ring: '#B7E4C7',
  },
  {
    id: 'avatar-06',
    label: 'Global Markets',
    icon: 'global',
    bg: '#1E293B',
    fg: '#FFFFFF',
    ring: '#C5F500',
  },
  {
    id: 'avatar-07',
    label: 'Market Trend Indicators',
    icon: 'trend_spline',
    bg: '#F1F5F9',
    fg: '#111318',
    ring: '#CBD5E1',
  },
  {
    id: 'avatar-08',
    label: 'Financial Technology',
    icon: 'fintech',
    bg: '#17191F',
    fg: '#D3F3B4',
    ring: '#2D3342',
  },
  {
    id: 'avatar-09',
    label: 'Investment Strategy',
    icon: 'strategy',
    bg: '#132033',
    fg: '#C5F500',
    ring: '#263B59',
  },
  {
    id: 'avatar-10',
    label: 'Wealth Management',
    icon: 'wealth',
    bg: '#F8FAFC',
    fg: '#111827',
    ring: '#DCE7F6',
  },
];

export function getPresetAvatar(id) {
  return PRESET_AVATARS.find((a) => a.id === id) || null;
}
