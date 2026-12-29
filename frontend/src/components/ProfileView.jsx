import React, { useEffect, useRef, useState } from 'react';
import {
  Activity,
  AlertCircle,
  ArrowRight,
  Check,
  CheckCircle2,
  ChevronDown,
  Globe,
  Loader2,
  Lock,
  Mail,
  Pencil,
  Trash2,
  Upload,
  User as UserIcon,
  X,
} from 'lucide-react';
import { api } from '../api/client';
import { PRESET_AVATARS } from '../constants/avatars';
import UserAvatar, { PresetAvatarSvg } from './UserAvatar';

const ALLOWED_IMAGE_MIME = new Set(['image/jpeg', 'image/jpg', 'image/png', 'image/webp']);
const ALLOWED_IMAGE_EXT = /\.(jpg|jpeg|png|webp)$/i;
const MAX_AVATAR_BYTES = 2 * 1024 * 1024; // 2 MB

function formatMemberDate(dateStr) {
  if (!dateStr) return null;
  try {
    return new Date(dateStr).toLocaleDateString('en-US', {
      day: 'numeric',
      month: 'short',
      year: 'numeric',
    });
  } catch {
    return null;
  }
}

export default function ProfileView({
  user,
  onUserUpdated,
  onNavigateToActivity,
}) {
  // Personal Information State
  const [fullName, setFullName] = useState(user?.full_name || '');
  const [email, setEmail] = useState(user?.email || '');
  const [currentPassword, setCurrentPassword] = useState('');
  const [defaultMarket, setDefaultMarket] = useState(user?.default_market || 'US');

  // Form Save State
  const [saving, setSaving] = useState(false);
  const [statusMessage, setStatusMessage] = useState(null);
  const [errorMessage, setErrorMessage] = useState(null);

  // Click-to-Edit Profile Picture Modal State
  const [avatarModalOpen, setAvatarModalOpen] = useState(false);
  const [avatarModalStep, setAvatarModalStep] = useState('preview'); // 'preview' | 'edit'
  const [draftAvatarType, setDraftAvatarType] = useState(user?.avatar_type || 'initials');
  const [draftAvatarUrl, setDraftAvatarUrl] = useState(user?.avatar_url || null);
  const [draftFile, setDraftFile] = useState(null);
  const [draftPreviewSrc, setDraftPreviewSrc] = useState(null);
  const [modalError, setModalError] = useState(null);
  const [savingAvatar, setSavingAvatar] = useState(false);

  const fileInputRef = useRef(null);

  // Sync local form state when authenticated user prop updates
  useEffect(() => {
    setFullName(user?.full_name || '');
    setEmail(user?.email || '');
    setCurrentPassword('');
    setDefaultMarket(user?.default_market || 'US');
  }, [
    user?.full_name,
    user?.email,
    user?.default_market,
  ]);

  // Auto-dismiss transient success notifications (e.g. "Profile picture removed.") after ~3 seconds
  useEffect(() => {
    if (!statusMessage) return undefined;
    const timer = setTimeout(() => {
      setStatusMessage(null);
    }, 3000);
    return () => clearTimeout(timer);
  }, [statusMessage]);

  // Clean up modal preview ObjectURL
  useEffect(() => {
    return () => {
      if (draftPreviewSrc) URL.revokeObjectURL(draftPreviewSrc);
    };
  }, [draftPreviewSrc]);

  // Close Profile Picture Modal on Escape
  useEffect(() => {
    if (!avatarModalOpen) return undefined;
    const onKeyDown = (e) => {
      if (e.key === 'Escape') {
        closeAvatarModal();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [avatarModalOpen]);

  const openAvatarModal = () => {
    if (draftPreviewSrc) {
      URL.revokeObjectURL(draftPreviewSrc);
      setDraftPreviewSrc(null);
    }
    setDraftAvatarType(user?.avatar_type || 'initials');
    setDraftAvatarUrl(user?.avatar_url || null);
    setDraftFile(null);
    setModalError(null);
    setAvatarModalStep('preview');
    setAvatarModalOpen(true);
  };

  const closeAvatarModal = () => {
    if (savingAvatar) return;
    if (draftPreviewSrc) {
      URL.revokeObjectURL(draftPreviewSrc);
      setDraftPreviewSrc(null);
    }
    setDraftFile(null);
    setModalError(null);
    setAvatarModalOpen(false);
  };

  const handleSelectDraftPreset = (presetId) => {
    setModalError(null);
    if (draftPreviewSrc) {
      URL.revokeObjectURL(draftPreviewSrc);
      setDraftPreviewSrc(null);
    }
    setDraftFile(null);
    setDraftAvatarType('preset');
    setDraftAvatarUrl(presetId);
  };

  const handleDraftFileChange = (e) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;

    setModalError(null);
    if (!ALLOWED_IMAGE_MIME.has(file.type.toLowerCase()) && !ALLOWED_IMAGE_EXT.test(file.name)) {
      setModalError('Please select a JPG, JPEG, PNG, or WebP image file.');
      return;
    }
    if (file.size > MAX_AVATAR_BYTES) {
      setModalError('Image exceeds the 2 MB maximum size limit.');
      return;
    }

    const previewUrl = URL.createObjectURL(file);
    setDraftPreviewSrc((prev) => {
      if (prev) URL.revokeObjectURL(prev);
      return previewUrl;
    });
    setDraftFile(file);
    setDraftAvatarType('uploaded');
  };

  const handleStageRemovePhoto = () => {
    setModalError(null);
    if (draftPreviewSrc) {
      URL.revokeObjectURL(draftPreviewSrc);
      setDraftPreviewSrc(null);
    }
    setDraftFile(null);
    setDraftAvatarType('initials');
    setDraftAvatarUrl(null);
  };

  const handleSaveAvatarModal = async () => {
    setModalError(null);
    setErrorMessage(null);
    setStatusMessage(null);
    setSavingAvatar(true);

    try {
      let updated = null;
      let msg = 'Profile picture updated.';

      if (draftFile) {
        updated = await api.uploadAvatar(draftFile);
        msg = 'Profile photo uploaded successfully.';
      } else if (draftAvatarType === 'preset' && draftAvatarUrl) {
        updated = await api.updateProfile({
          avatar_type: 'preset',
          avatar_url: draftAvatarUrl,
        });
        msg = 'Profile avatar updated.';
      } else if (draftAvatarType === 'initials') {
        updated = await api.deleteAvatar();
        msg = 'Profile picture removed.';
      } else {
        closeAvatarModal();
        setSavingAvatar(false);
        return;
      }

      if (onUserUpdated && updated) onUserUpdated(updated);
      if (draftPreviewSrc) {
        URL.revokeObjectURL(draftPreviewSrc);
        setDraftPreviewSrc(null);
      }
      setDraftFile(null);
      setAvatarModalOpen(false);
      setStatusMessage(msg);
    } catch (err) {
      setModalError(err.message || 'Failed to update profile picture.');
    } finally {
      setSavingAvatar(false);
    }
  };

  const emailChanged = email.trim().toLowerCase() !== (user?.email || '').toLowerCase();

  const hasUnsavedChanges =
    fullName.trim() !== (user?.full_name || '') ||
    emailChanged ||
    defaultMarket !== (user?.default_market || 'US');

  const handleMarketOrCurrencyChange = (nextMarket) => {
    setDefaultMarket(nextMarket === 'IN' ? 'IN' : 'US');
  };

  const handleCancelChanges = () => {
    setFullName(user?.full_name || '');
    setEmail(user?.email || '');
    setCurrentPassword('');
    setDefaultMarket(user?.default_market || 'US');
    setErrorMessage(null);
    setStatusMessage(null);
  };

  const handleSaveProfile = async (e) => {
    e.preventDefault();
    setErrorMessage(null);
    setStatusMessage(null);

    if (fullName.trim().length < 2) {
      setErrorMessage('Full name must be at least 2 characters.');
      return;
    }
    const trimmedEmail = email.trim();
    if (trimmedEmail && !trimmedEmail.includes('@')) {
      setErrorMessage('Please enter a valid email address.');
      return;
    }
    if (!trimmedEmail && user?.email) {
      setErrorMessage('Email address cannot be cleared from an email-registered account.');
      return;
    }
    if (emailChanged && trimmedEmail && !currentPassword) {
      setErrorMessage('Please enter your current password to update your email address.');
      return;
    }

    setSaving(true);
    try {
      const payload = {
        full_name: fullName.trim(),
        default_market: defaultMarket,
      };
      if (emailChanged && trimmedEmail) {
        payload.email = trimmedEmail.toLowerCase();
        payload.current_password = currentPassword;
      }

      const updated = await api.updateProfile(payload);
      if (onUserUpdated) onUserUpdated(updated);
      setCurrentPassword('');
      setStatusMessage('Personal information saved successfully.');
    } catch (err) {
      setErrorMessage(err.message || 'Failed to save personal information.');
    } finally {
      setSaving(false);
    }
  };

  const memberSince = formatMemberDate(user?.created_at);

  const previewUserDraft = {
    ...user,
    avatar_type: draftAvatarType,
    avatar_url: draftAvatarUrl,
  };

  const hasDraftAvatarChanges =
    Boolean(draftFile) ||
    draftAvatarType !== (user?.avatar_type || 'initials') ||
    draftAvatarUrl !== (user?.avatar_url || null);

  return (
    <div className="space-y-6 animate-fadeIn">
      {/* 1. Profile Header Card with Click-to-Edit Circular Avatar */}
      <div className="bg-white rounded-3xl p-6 sm:p-8 border border-[#DCE7F6] shadow-xs">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-5">
          <div className="flex items-center gap-4 sm:gap-5 min-w-0">
            <button
              type="button"
              onClick={openAvatarModal}
              title="View or edit profile picture"
              aria-label="Open profile picture editor"
              className="relative group rounded-full cursor-pointer focus:outline-none focus:ring-3 focus:ring-[#C5F500] shrink-0"
            >
              <UserAvatar
                user={user}
                size="xl"
                className="group-hover:opacity-90 transition"
              />
              <span className="absolute -bottom-0.5 -right-0.5 w-7 h-7 rounded-full bg-[#17191F] text-[#C5F500] border-2 border-white shadow-sm flex items-center justify-center group-hover:scale-105 transition">
                <Pencil className="w-3.5 h-3.5" />
              </span>
            </button>

            <div className="min-w-0 space-y-1.5">
              <h2 className="text-xl sm:text-2xl font-black text-[#111318] tracking-tight truncate">
                {user?.full_name || 'FinCrew Analyst'}
              </h2>

              <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs">
                <div className="inline-flex items-center gap-2">
                  <span className="inline-flex items-center gap-1.5 font-semibold text-[#475569]">
                    <Mail className="w-3.5 h-3.5 text-gray-400" />
                    <span>{user?.email || 'No email linked'}</span>
                  </span>
                  {user?.email && user?.email_verified !== false && (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-[#E8F8EA] text-[#1E7E34] text-[10px] font-black">
                      <CheckCircle2 className="w-3 h-3" />
                      <span>Email Verified</span>
                    </span>
                  )}
                </div>
              </div>
            </div>
          </div>

          <div className="flex flex-wrap md:flex-col md:items-end gap-2 shrink-0">
            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-[#F8FAFC] border border-[#DCE7F6] text-xs font-bold text-[#111318]">
              <Globe className="w-3.5 h-3.5 text-[#1E7E34]" />
              <span>
                {user?.default_market === 'IN' ? 'India • INR (₹)' : 'US Market • USD ($)'}
              </span>
            </span>
            {memberSince && (
              <span className="text-[11px] font-semibold text-[#64748B] px-1">
                Member since {memberSince}
              </span>
            )}
          </div>
        </div>
      </div>

      {/* Feedback Banners */}
      {errorMessage && (
        <div className="p-4 rounded-2xl bg-rose-50 border border-rose-200 text-xs text-rose-800 flex items-start gap-2.5 animate-fadeIn">
          <AlertCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
          <span className="font-semibold">{errorMessage}</span>
        </div>
      )}
      {statusMessage && (
        <div className="p-4 rounded-2xl bg-[#E8F8EA] border border-[#C3E6CB] text-xs text-[#1E7E34] flex items-start gap-2.5 animate-fadeIn">
          <CheckCircle2 className="w-4 h-4 text-[#1E7E34] shrink-0 mt-0.5" />
          <span className="font-bold">{statusMessage}</span>
        </div>
      )}

      {/* 2. Full-Width Personal Information Section */}
      <div className="w-full bg-white rounded-3xl p-6 sm:p-8 border border-[#DCE7F6] shadow-xs">
        <form onSubmit={handleSaveProfile} className="space-y-4">
          <div className="flex items-center gap-2.5 pb-1">
            <UserIcon className="w-4 h-4 text-[#111318]" />
            <h3 className="text-base font-black text-[#111318] tracking-tight">
              Personal Information
            </h3>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {/* Full Name */}
            <div className="space-y-1.5">
              <label
                htmlFor="profile-full-name"
                className="text-xs font-bold text-[#64748B] uppercase tracking-wider block"
              >
                Full Name
              </label>
              <input
                id="profile-full-name"
                type="text"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                required
                minLength={2}
                maxLength={100}
                className="w-full h-11 px-4 rounded-2xl border border-[#DCE7F6] bg-white text-sm font-bold text-[#111318] focus:outline-none focus:ring-2 focus:ring-[#C5F500]"
              />
            </div>

            {/* Email Address */}
            <div className="space-y-1.5">
              <label
                htmlFor="profile-email"
                className="text-xs font-bold text-[#64748B] uppercase tracking-wider block"
              >
                Email Address
              </label>
              <input
                id="profile-email"
                type="email"
                placeholder={user?.email ? '' : 'Add an email address (optional)'}
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required={Boolean(user?.email)}
                className="w-full h-11 px-4 rounded-2xl border border-[#DCE7F6] bg-white text-sm font-bold text-[#111318] placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-[#C5F500]"
              />
            </div>
          </div>

          {emailChanged && email.trim() && (
            <div className="space-y-1.5 animate-fadeIn">
              <label
                htmlFor="profile-current-password"
                className="text-[11px] font-bold text-amber-800 flex items-center gap-1.5"
              >
                <Lock className="w-3 h-3" />
                <span>Confirm current password to update account email:</span>
              </label>
              <input
                id="profile-current-password"
                type="password"
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
                placeholder="Enter current password"
                required
                className="w-full md:max-w-md h-10 px-4 rounded-xl border border-amber-300 bg-amber-50/40 text-sm text-[#111318] focus:outline-none focus:ring-2 focus:ring-[#C5F500]"
              />
            </div>
          )}

          {/* Preferred Market & Currency */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {/* Preferred Stock Market */}
            <div className="space-y-1.5">
              <label
                htmlFor="profile-preferred-market"
                className="text-xs font-bold text-[#64748B] uppercase tracking-wider block"
              >
                Preferred Stock Market
              </label>
              <div className="relative">
                <select
                  id="profile-preferred-market"
                  value={defaultMarket}
                  onChange={(e) => handleMarketOrCurrencyChange(e.target.value)}
                  className="appearance-none w-full h-11 pl-4 pr-11 rounded-2xl border border-[#DCE7F6] bg-[#F8FAFC] text-sm font-bold text-[#111318] focus:outline-none focus:ring-2 focus:ring-[#C5F500] cursor-pointer"
                >
                  <option value="IN">🇮🇳 India (NSE)</option>
                  <option value="US">🇺🇸 United States (NASDAQ / NYSE)</option>
                </select>
                <ChevronDown className="w-4 h-4 text-gray-500 fincrew-select-chevron" />
              </div>
            </div>

            {/* Preferred Currency */}
            <div className="space-y-1.5">
              <label
                htmlFor="profile-preferred-currency"
                className="text-xs font-bold text-[#64748B] uppercase tracking-wider block"
              >
                Preferred Currency
              </label>
              <div className="relative">
                <select
                  id="profile-preferred-currency"
                  value={defaultMarket}
                  onChange={(e) => handleMarketOrCurrencyChange(e.target.value)}
                  className="appearance-none w-full h-11 pl-4 pr-11 rounded-2xl border border-[#DCE7F6] bg-[#F8FAFC] text-sm font-bold text-[#111318] focus:outline-none focus:ring-2 focus:ring-[#C5F500] cursor-pointer"
                >
                  <option value="IN">INR (₹) — Indian Rupee</option>
                  <option value="US">USD ($) — US Dollar</option>
                </select>
                <ChevronDown className="w-4 h-4 text-gray-500 fincrew-select-chevron" />
              </div>
            </div>
          </div>

          {/* Save / Cancel Controls */}
          <div className="pt-2 flex flex-wrap items-center gap-3">
            <button
              type="submit"
              disabled={saving || !hasUnsavedChanges}
              className="h-11 px-6 rounded-full bg-[#C5F500] hover:bg-[#b8e600] text-[#111318] font-black text-xs sm:text-sm inline-flex items-center gap-2 shadow-xs transition cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {saving ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  <span>Saving...</span>
                </>
              ) : (
                <span>Save Changes</span>
              )}
            </button>

            <button
              type="button"
              onClick={handleCancelChanges}
              disabled={saving || !hasUnsavedChanges}
              className="h-11 px-5 rounded-full bg-gray-100 hover:bg-gray-200 text-gray-700 font-bold text-xs sm:text-sm transition cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed"
            >
              Cancel Changes
            </button>
          </div>
        </form>
      </div>

      {/* 3. Compact My Research Activity Navigation Link */}
      {onNavigateToActivity && (
        <div>
          <button
            type="button"
            onClick={onNavigateToActivity}
            className="inline-flex items-center gap-2.5 px-4 py-2.5 rounded-2xl bg-white hover:bg-[#F8FAFC] border border-[#DCE7F6] shadow-xs text-xs font-black text-[#111318] transition group cursor-pointer"
          >
            <Activity className="w-3.5 h-3.5 text-[#1E7E34]" />
            <span>My Research Activity</span>
            <ArrowRight className="w-3.5 h-3.5 text-gray-500 group-hover:translate-x-0.5 transition" />
          </button>
        </div>
      )}

      {/* Click-to-Edit Profile Picture Modal Overlay */}
      {avatarModalOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Profile Picture"
          onClick={closeAvatarModal}
          className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-[#0F172A]/45 backdrop-blur-sm animate-fadeIn"
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-md rounded-3xl bg-white border border-[#DCE7F6] shadow-2xl p-6 space-y-5 relative"
          >
            <div className="flex items-center justify-between">
              <h3 className="text-base font-black text-[#111318] tracking-tight">
                {avatarModalStep === 'edit' ? 'Edit Profile Picture' : 'Profile Picture'}
              </h3>
              <button
                type="button"
                onClick={closeAvatarModal}
                disabled={savingAvatar}
                aria-label="Close profile picture modal"
                className="w-8 h-8 rounded-full bg-[#F8FAFC] hover:bg-gray-100 border border-[#DCE7F6] flex items-center justify-center text-[#475569] hover:text-[#111318] transition cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {modalError && (
              <div className="p-3 rounded-2xl bg-rose-50 border border-rose-200 text-xs text-rose-800 flex items-start gap-2">
                <AlertCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                <span className="font-semibold">{modalError}</span>
              </div>
            )}

            {avatarModalStep === 'preview' ? (
              <div className="flex flex-col items-center text-center space-y-4 py-2">
                <UserAvatar user={user} size="xl" className="w-28 h-28 text-3xl" />
                <div className="space-y-0.5">
                  <div className="text-sm font-black text-[#111318]">
                    {user?.full_name || 'FinCrew Analyst'}
                  </div>
                  <div className="text-xs text-[#64748B]">
                    {user?.avatar_type === 'uploaded'
                      ? 'Uploaded personal photo'
                      : user?.avatar_type === 'preset'
                      ? 'Finance-themed avatar'
                      : 'Default initials badge'}
                  </div>
                </div>

                <div className="flex items-center gap-3 pt-1">
                  <button
                    type="button"
                    onClick={() => setAvatarModalStep('edit')}
                    className="h-10 px-5 rounded-full bg-[#17191F] hover:bg-black text-[#C5F500] text-xs font-black inline-flex items-center gap-2 transition cursor-pointer"
                  >
                    <Pencil className="w-3.5 h-3.5" />
                    <span>Edit</span>
                  </button>
                  <button
                    type="button"
                    onClick={closeAvatarModal}
                    className="h-10 px-4 rounded-full bg-gray-100 hover:bg-gray-200 text-gray-700 text-xs font-bold transition cursor-pointer"
                  >
                    Close
                  </button>
                </div>
              </div>
            ) : (
              <div className="space-y-5">
                {/* Live Circular Preview */}
                <div className="flex items-center gap-4 p-3.5 rounded-2xl bg-[#F8FAFC] border border-[#DCE7F6]">
                  <UserAvatar
                    user={previewUserDraft}
                    previewSrc={draftPreviewSrc}
                    size="lg"
                  />
                  <div className="min-w-0 flex-1">
                    <div className="text-xs font-black text-[#111318]">
                      Preview
                    </div>
                    <div className="text-[11px] text-[#64748B] truncate">
                      {draftFile
                        ? draftFile.name
                        : draftAvatarType === 'preset'
                        ? PRESET_AVATARS.find((p) => p.id === draftAvatarUrl)?.label || 'Finance Avatar'
                        : 'Default initials avatar'}
                    </div>
                  </div>
                  {(draftAvatarType === 'preset' || draftAvatarType === 'uploaded' || draftFile) && (
                    <button
                      type="button"
                      onClick={handleStageRemovePhoto}
                      disabled={savingAvatar}
                      className="px-3 py-1.5 rounded-full text-[11px] font-bold text-rose-600 hover:bg-rose-50 border border-rose-200/80 inline-flex items-center gap-1 transition cursor-pointer shrink-0"
                    >
                      <Trash2 className="w-3 h-3" />
                      <span>Remove Photo</span>
                    </button>
                  )}
                </div>

                {/* 10 Finance-Themed Default Avatars */}
                <div className="space-y-2.5">
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] font-black uppercase tracking-wider text-[#64748B]">
                      Choose Finance Avatar
                    </span>
                    <span className="text-[11px] font-semibold text-gray-400">10 icons</span>
                  </div>
                  <div className="grid grid-cols-5 gap-3">
                    {PRESET_AVATARS.map((preset) => {
                      const isSelected =
                        !draftFile &&
                        draftAvatarType === 'preset' &&
                        draftAvatarUrl === preset.id;
                      return (
                        <button
                          key={preset.id}
                          type="button"
                          onClick={() => handleSelectDraftPreset(preset.id)}
                          disabled={savingAvatar}
                          title={preset.label}
                          aria-label={preset.label}
                          className={`relative aspect-square rounded-full p-0.5 transition-all cursor-pointer ${
                            isSelected
                              ? 'ring-3 ring-[#C5F500] shadow-md scale-105 bg-[#17191F]'
                              : 'hover:ring-2 hover:ring-gray-300'
                          }`}
                        >
                          <PresetAvatarSvg preset={preset} className="w-full h-full" />
                          {isSelected && (
                            <span className="absolute -bottom-0.5 -right-0.5 w-5 h-5 rounded-full bg-[#17191F] text-[#C5F500] border-2 border-white flex items-center justify-center shadow-xs">
                              <Check className="w-3 h-3 stroke-[3]" />
                            </span>
                          )}
                        </button>
                      );
                    })}
                  </div>
                </div>

                {/* Upload Personal Photo */}
                <div className="p-3.5 rounded-2xl bg-[#F8FAFC] border border-dashed border-[#C3D6F0] flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <div className="text-xs font-black text-[#111318]">
                      Upload Personal Photo
                    </div>
                    <div className="text-[11px] text-[#64748B]">
                      JPG, JPEG, PNG or WebP (max 2 MB)
                    </div>
                  </div>
                  <input
                    ref={fileInputRef}
                    type="file"
                    accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"
                    onChange={handleDraftFileChange}
                    className="hidden"
                  />
                  <button
                    type="button"
                    onClick={() => fileInputRef.current?.click()}
                    disabled={savingAvatar}
                    className="px-3.5 py-2 rounded-full bg-[#17191F] hover:bg-black text-[#C5F500] text-xs font-black inline-flex items-center gap-1.5 transition cursor-pointer shrink-0"
                  >
                    <Upload className="w-3.5 h-3.5" />
                    <span>Upload Photo</span>
                  </button>
                </div>

                {/* Save & Cancel Actions */}
                <div className="flex items-center justify-end gap-2.5 pt-1">
                  <button
                    type="button"
                    onClick={closeAvatarModal}
                    disabled={savingAvatar}
                    className="h-10 px-4 rounded-full bg-gray-100 hover:bg-gray-200 text-gray-700 text-xs font-bold transition cursor-pointer disabled:opacity-50"
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    onClick={handleSaveAvatarModal}
                    disabled={savingAvatar || !hasDraftAvatarChanges}
                    className="h-10 px-5 rounded-full bg-[#C5F500] hover:bg-[#b8e600] text-[#111318] text-xs font-black inline-flex items-center gap-1.5 transition cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
                  >
                    {savingAvatar ? (
                      <>
                        <Loader2 className="w-3.5 h-3.5 animate-spin" />
                        <span>Saving...</span>
                      </>
                    ) : (
                      <span>Save</span>
                    )}
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
