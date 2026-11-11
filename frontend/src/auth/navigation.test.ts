import { describe, expect, it } from "vitest";
import { getReturnPath, getUserInitials } from "./navigation";

describe("auth navigation helpers", () => {
  it("uses the first and last name initials, falling back to the email prefix", () => {
    expect(getUserInitials("Chandu M05", "chandu@example.com")).toBe("CM");
    expect(getUserInitials(null, "analyst@example.com")).toBe("AN");
    expect(getUserInitials("  Analyst  ", null)).toBe("AN");
  });

  it("returns a safe in-app route after login", () => {
    expect(getReturnPath({ pathname: "/research/abc", search: "?tab=evidence", hash: "#claims" }))
      .toBe("/research/abc?tab=evidence#claims");
    expect(getReturnPath({ pathname: "//example.com" })).toBe("/");
    expect(getReturnPath({ pathname: "/session-expired" })).toBe("/");
    expect(getReturnPath(null)).toBe("/");
  });
});
