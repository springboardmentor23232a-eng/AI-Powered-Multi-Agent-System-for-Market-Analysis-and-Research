import React, { useState, useEffect } from 'react';
import {
  Activity,
  CheckCircle2,
  GitCompare,
  History,
  LayoutGrid,
  LogOut,
  Mail,
  Menu,
  Phone,
  Search,
  ShieldCheck,
  User as UserIcon,
  X,
} from 'lucide-react';
import FinCrewLogo from './FinCrewLogo';
import UserAvatar from './UserAvatar';

export default function TopNav({
  activeTab,
  setActiveTab,
  user,
  onLogout,
  onOpenQuickResearch,
}) {
  const [profileOpen, setProfileOpen] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  // Close account overlay on Escape key press
  useEffect(() => {
    if (!profileOpen) return undefined;
    const handleKeyDown = (event) => {
      if (event.key === 'Escape') {
        setProfileOpen(false);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [profileOpen]);

  const navItems = [
    {
      id: 'dashboard',
      label: 'Dashboard',
      icon: LayoutGrid,
    },
    {
      id: 'research',
      label: 'Stock Research',
      icon: Search,
    },
    {
      id: 'history',
      label: 'Research History',
      icon: History,
    },
    {
      id: 'compare',
      label: 'Stock Comparison',
      icon: GitCompare,
    },
  ];

  const handleNavClick = (tabId) => {
    setActiveTab(tabId);
    setMobileMenuOpen(false);
  };

  return (
    <>
      <header className="w-full bg-[#EAF2FF] pt-4 px-4 sm:px-8 pb-3 select-none">
        <div className="max-w-7xl mx-auto flex items-center justify-between gap-4">
          {/* Left: FinCrew Brand Logo */}
          <div
            onClick={() => handleNavClick('dashboard')}
            className="cursor-pointer shrink-0"
          >
            <FinCrewLogo variant="bars" />
          </div>

          {/* Center: Deep Charcoal Pill Navigation Bar (Desktop) */}
          <nav className="hidden md:flex items-center bg-[#17191F] text-white rounded-full p-1 shadow-md border border-[#232731]">
            {navItems.map((item) => {
              const isActive =
                activeTab === item.id ||
                (item.id === 'research' && activeTab === 'report');
              const Icon = item.icon;

              return (
                <button
                  key={item.id}
                  onClick={() => handleNavClick(item.id)}
                  className={`flex items-center gap-2 px-4 lg:px-5 py-2 rounded-full text-xs lg:text-[13px] font-bold transition-all cursor-pointer ${
                    isActive
                      ? 'bg-[#C5F500] text-[#111318] shadow-xs'
                      : 'text-gray-300 hover:text-white hover:bg-white/5'
                  }`}
                >
                  {item.id === 'dashboard' && <Icon className="w-3.5 h-3.5" />}
                  <span>{item.label}</span>
                </button>
              );
            })}
          </nav>

          {/* Right: Clickable User Profile Pill */}
          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={() => setProfileOpen(true)}
              title={`${user?.full_name || 'User Profile'}`}
              aria-haspopup="dialog"
              aria-expanded={profileOpen}
              className="flex items-center gap-2 pr-2.5 sm:pr-3.5 pl-1 py-1 rounded-full bg-white/85 hover:bg-white border border-[#DCE7F6] shadow-xs hover:ring-2 hover:ring-[#C5F500]/70 transition-all cursor-pointer"
            >
              <UserAvatar user={user} size="sm" />
              <span className="hidden sm:inline text-xs font-black text-[#111318] max-w-[140px] truncate">
                {user?.full_name || 'Profile'}
              </span>
            </button>

            {/* Mobile Menu Toggle Button */}
            <button
              type="button"
              onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
              className="md:hidden w-9 h-9 rounded-full bg-white border border-[#DCE7F6] shadow-xs flex items-center justify-center text-[#111318] hover:bg-gray-50 transition cursor-pointer"
              aria-label="Toggle Navigation Menu"
            >
              {mobileMenuOpen ? <X className="w-4 h-4" /> : <Menu className="w-4 h-4" />}
            </button>
          </div>
        </div>

        {/* Mobile Menu Overlay / Drawer */}
        {mobileMenuOpen && (
          <div className="md:hidden mt-3 p-4 bg-[#17191F] text-white rounded-3xl shadow-xl border border-[#232731] space-y-2 animate-fadeIn">
            {navItems.map((item) => {
              const isActive = activeTab === item.id;
              const Icon = item.icon;
              return (
                <button
                  key={item.id}
                  onClick={() => handleNavClick(item.id)}
                  className={`w-full flex items-center gap-3 px-4 py-3 rounded-2xl text-xs font-bold transition ${
                    isActive
                      ? 'bg-[#C5F500] text-[#111318]'
                      : 'text-gray-300 hover:text-white hover:bg-white/10'
                  }`}
                >
                  <Icon className="w-4 h-4" />
                  <span>{item.label}</span>
                </button>
              );
            })}

            <div className="pt-2 border-t border-gray-800 flex items-center justify-between text-xs text-gray-400 px-2 gap-2">
              <button
                type="button"
                onClick={() => {
                  setMobileMenuOpen(false);
                  setProfileOpen(true);
                }}
                className="flex items-center gap-2.5 min-w-0 text-left cursor-pointer"
              >
                <UserAvatar user={user} size="sm" />
                <div className="min-w-0">
                  <div className="font-bold text-white truncate">{user?.full_name}</div>
                  <div className="text-[11px] truncate">{user?.email || user?.phone_number || ''}</div>
                </div>
              </button>
              <div className="flex items-center gap-1.5 shrink-0">
                <button
                  onClick={() => handleNavClick('profile')}
                  className="px-2.5 py-1.5 rounded-xl bg-white/10 text-white font-bold hover:bg-[#C5F500] hover:text-[#111318] transition cursor-pointer"
                >
                  Profile
                </button>
                <button
                  onClick={() => handleNavClick('activity')}
                  className="px-2.5 py-1.5 rounded-xl bg-white/10 text-white font-bold hover:bg-[#C5F500] hover:text-[#111318] transition cursor-pointer"
                >
                  Activity
                </button>
                <button
                  onClick={() => {
                    setMobileMenuOpen(false);
                    if (onLogout) onLogout();
                  }}
                  className="px-2.5 py-1.5 rounded-xl bg-red-950/40 text-red-400 font-bold hover:bg-red-900/50 cursor-pointer"
                >
                  Log Out
                </button>
              </div>
            </div>
          </div>
        )}
      </header>

      {/* Centered Account Overlay / Modal with Blurred Darkened Backdrop */}
      {profileOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Account Menu"
          onClick={() => setProfileOpen(false)}
          className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-[#0F172A]/45 backdrop-blur-sm animate-fadeIn"
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-sm rounded-3xl bg-white border border-[#DCE7F6] shadow-2xl p-6 space-y-5 relative"
          >
            <button
              type="button"
              onClick={() => setProfileOpen(false)}
              aria-label="Close account modal"
              className="absolute top-4 right-4 w-8 h-8 rounded-full bg-[#F8FAFC] hover:bg-gray-100 border border-[#DCE7F6] flex items-center justify-center text-[#475569] hover:text-[#111318] transition cursor-pointer"
            >
              <X className="w-4 h-4" />
            </button>

            {/* User Identity & Verification Status Summary */}
            <div className="flex flex-col items-center text-center pt-1 space-y-2.5">
              <UserAvatar user={user} size="lg" />
              <div className="min-w-0 w-full space-y-1">
                <div className="text-lg font-black text-[#111318] truncate">
                  {user?.full_name || 'FinCrew Analyst'}
                </div>
                <div className="text-xs font-medium text-[#64748B] truncate flex items-center justify-center gap-1.5">
                  <Mail className="w-3.5 h-3.5 text-gray-400 shrink-0" />
                  <span className="truncate">{user?.email || 'No email linked'}</span>
                </div>
              </div>

              {/* Verification Status Badges */}
              <div className="flex flex-wrap items-center justify-center gap-2 pt-1">
                {user?.email ? (
                  user?.email_verified !== false ? (
                    <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-[#E8F8EA] text-[#1E7E34] text-[11px] font-bold">
                      <CheckCircle2 className="w-3 h-3" />
                      <span>Email Verified</span>
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-amber-50 text-amber-800 border border-amber-200 text-[11px] font-bold">
                      <Mail className="w-3 h-3" />
                      <span>Email Unverified</span>
                    </span>
                  )
                ) : (
                  <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-gray-100 text-gray-600 text-[11px] font-bold">
                    <Mail className="w-3 h-3" />
                    <span>No Email</span>
                  </span>
                )}

                {user?.phone_number ? (
                  user?.phone_verified ? (
                    <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-[#E8F8EA] text-[#1E7E34] text-[11px] font-bold">
                      <ShieldCheck className="w-3 h-3" />
                      <span>Phone Verified</span>
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-amber-50 text-amber-800 border border-amber-200 text-[11px] font-bold">
                      <Phone className="w-3 h-3" />
                      <span>Phone Pending</span>
                    </span>
                  )
                ) : (
                  <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-gray-100 text-gray-600 text-[11px] font-bold">
                    <Phone className="w-3 h-3" />
                    <span>No Phone</span>
                  </span>
                )}
              </div>
            </div>

            {/* Account Actions */}
            <div className="pt-2 border-t border-gray-100 space-y-2">
              <button
                type="button"
                onClick={() => {
                  setProfileOpen(false);
                  handleNavClick('profile');
                }}
                className={`w-full h-11 px-4 rounded-2xl flex items-center gap-3 text-xs font-black transition cursor-pointer ${
                  activeTab === 'profile'
                    ? 'bg-[#C5F500] text-[#111318]'
                    : 'bg-[#F8FAFC] hover:bg-[#EEF4FF] text-[#111318] border border-[#DCE7F6]'
                }`}
              >
                <UserIcon className="w-4 h-4 shrink-0" />
                <span>View Profile</span>
              </button>

              <button
                type="button"
                onClick={() => {
                  setProfileOpen(false);
                  handleNavClick('activity');
                }}
                className={`w-full h-11 px-4 rounded-2xl flex items-center gap-3 text-xs font-black transition cursor-pointer ${
                  activeTab === 'activity'
                    ? 'bg-[#C5F500] text-[#111318]'
                    : 'bg-[#F8FAFC] hover:bg-[#EEF4FF] text-[#111318] border border-[#DCE7F6]'
                }`}
              >
                <Activity className="w-4 h-4 shrink-0" />
                <span>My Research Activity</span>
              </button>

              <button
                type="button"
                onClick={() => {
                  setProfileOpen(false);
                  if (onLogout) onLogout();
                }}
                className="w-full h-11 px-4 rounded-2xl flex items-center gap-3 text-xs font-black text-rose-600 bg-rose-50/70 hover:bg-rose-100/80 border border-rose-200/70 transition cursor-pointer"
              >
                <LogOut className="w-4 h-4 shrink-0" />
                <span>Log Out</span>
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
