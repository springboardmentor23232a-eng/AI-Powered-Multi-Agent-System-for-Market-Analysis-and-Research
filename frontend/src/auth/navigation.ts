export function getReturnPath(from: unknown): string {
  if (!from || typeof from !== "object" || !("pathname" in from)) return "/";
  const location = from as { pathname?: unknown; search?: unknown; hash?: unknown };
  if (typeof location.pathname !== "string" ||
      !location.pathname.startsWith("/") ||
      location.pathname.startsWith("//") ||
      location.pathname.includes(":") ||
      location.pathname === "/login" ||
      location.pathname === "/session-expired") {
    return "/";
  }
  const search = typeof location.search === "string" ? location.search : "";
  const hash = typeof location.hash === "string" ? location.hash : "";
  return `${location.pathname}${search}${hash}`;
}

export function getUserInitials(fullName: string | null | undefined, email: string | null | undefined): string {
  const nameParts = fullName?.trim().split(/\s+/).filter(Boolean) ?? [];
  if (nameParts.length > 1) {
    return `${nameParts[0][0]}${nameParts[nameParts.length - 1][0]}`.toUpperCase();
  }
  const label = nameParts[0] || email?.split("@")[0]?.trim() || "User";
  return label.slice(0, 2).toUpperCase();
}
