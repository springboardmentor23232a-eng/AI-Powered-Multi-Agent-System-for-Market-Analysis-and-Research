import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const playwrightCandidate = "/home/chandu/.npm/_npx/e41f203b7505f1fb/node_modules/playwright";
const { chromium } = require(playwrightCandidate);

const OUTPUT_DIR = path.resolve("docs/ui/screenshots");
if (!fs.existsSync(OUTPUT_DIR)) {
  fs.mkdirSync(OUTPUT_DIR, { recursive: true });
}

async function capture() {
  console.log("Launching Chromium for pitch-dark screenshot suite...");
  const browser = await chromium.launch({ headless: true });

  // 1. Unauthenticated context (Landing, Login, Session Expired)
  const unauthContext = await browser.newContext({
    viewport: { width: 1440, height: 900 },
    deviceScaleFactor: 2, // Retina 2x high-DPI crisp rendering
  });
  const unauthPage = await unauthContext.newPage();

  console.log("Capturing 01-landing-page.png...");
  await unauthPage.goto("http://localhost:5173/landing", { waitUntil: "networkidle" });
  await unauthPage.waitForTimeout(600);
  await unauthPage.screenshot({ path: path.join(OUTPUT_DIR, "01-landing-page.png"), fullPage: false });

  console.log("Capturing 02-login-page.png...");
  await unauthPage.goto("http://localhost:5173/login", { waitUntil: "networkidle" });
  await unauthPage.waitForTimeout(600);
  await unauthPage.screenshot({ path: path.join(OUTPUT_DIR, "02-login-page.png"), fullPage: false });

  console.log("Capturing 03-session-expired.png...");
  await unauthPage.goto("http://localhost:5173/session-expired", { waitUntil: "networkidle" });
  await unauthPage.waitForTimeout(600);
  await unauthPage.screenshot({ path: path.join(OUTPUT_DIR, "03-session-expired.png"), fullPage: false });

  // Mobile Landing
  const mobileUnauthContext = await browser.newContext({
    viewport: { width: 390, height: 844 },
    deviceScaleFactor: 2,
    isMobile: true,
  });
  const mobileUnauthPage = await mobileUnauthContext.newPage();
  console.log("Capturing 13-landing-mobile.png...");
  await mobileUnauthPage.goto("http://localhost:5173/landing", { waitUntil: "networkidle" });
  await mobileUnauthPage.waitForTimeout(600);
  await mobileUnauthPage.screenshot({ path: path.join(OUTPUT_DIR, "13-landing-mobile.png"), fullPage: false });
  await mobileUnauthContext.close();
  await unauthContext.close();

  // 2. Authenticated context
  const authContext = await browser.newContext({
    viewport: { width: 1440, height: 900 },
    deviceScaleFactor: 2,
  });
  const authPage = await authContext.newPage();

  console.log("Authenticating via Google / Gmail login...");
  await authPage.goto("http://localhost:5173/login", { waitUntil: "networkidle" });
  const googleBtn = authPage.getByRole("button", { name: "Continue with Google (Gmail)" });
  await googleBtn.click();
  await authPage.waitForTimeout(500);

  // Capture the Gmail chooser dialog
  await authPage.screenshot({ path: path.join(OUTPUT_DIR, "02b-gmail-login-modal.png"), fullPage: false });

  // Click chandu@gmail.com preset
  const chanduPreset = authPage.getByRole("button", { name: /chandu@gmail\.com/i });
  if (await chanduPreset.isVisible()) {
    await chanduPreset.click();
  }
  await authPage.waitForURL("http://localhost:5173/", { timeout: 10000 });
  await authPage.waitForTimeout(1000);

  console.log("Capturing 04-dashboard.png...");
  await authPage.screenshot({ path: path.join(OUTPUT_DIR, "04-dashboard.png"), fullPage: false });

  console.log("Capturing 05-stock-overview-bajfinance.png...");
  await authPage.goto("http://localhost:5173/stocks/BAJFINANCE", { waitUntil: "networkidle" });
  await authPage.waitForTimeout(1200);
  // Ensure Overview tab is active
  await authPage.screenshot({ path: path.join(OUTPUT_DIR, "05-stock-overview-bajfinance.png"), fullPage: false });

  console.log("Capturing 06-stock-financials-bajfinance.png...");
  const finTab = authPage.getByRole("button", { name: /financial statements/i });
  if (await finTab.isVisible()) {
    await finTab.click();
    await authPage.waitForTimeout(600);
    await authPage.screenshot({ path: path.join(OUTPUT_DIR, "06-stock-financials-bajfinance.png"), fullPage: false });
  }

  console.log("Capturing 07-stock-multi-agent-bajfinance.png...");
  const agentTab = authPage.getByRole("button", { name: /multi-agent intelligence/i });
  if (await agentTab.isVisible()) {
    await agentTab.click();
    await authPage.waitForTimeout(600);
    await authPage.screenshot({ path: path.join(OUTPUT_DIR, "07-stock-multi-agent-bajfinance.png"), fullPage: false });
  }

  console.log("Capturing 08-research-hub.png...");
  await authPage.goto("http://localhost:5173/research", { waitUntil: "networkidle" });
  await authPage.waitForTimeout(1000);
  await authPage.screenshot({ path: path.join(OUTPUT_DIR, "08-research-hub.png"), fullPage: false });

  console.log("Capturing 09-research-dossier-tcs.png...");
  await authPage.goto("http://localhost:5173/research/50ca84dd-7646-4301-90dd-3618804765f0", { waitUntil: "networkidle" });
  await authPage.waitForTimeout(1200);
  await authPage.screenshot({ path: path.join(OUTPUT_DIR, "09-research-dossier-tcs.png"), fullPage: false });

  console.log("Capturing 10-watchlist.png...");
  await authPage.goto("http://localhost:5173/watchlist", { waitUntil: "networkidle" });
  await authPage.waitForTimeout(1000);
  await authPage.screenshot({ path: path.join(OUTPUT_DIR, "10-watchlist.png"), fullPage: false });

  console.log("Capturing 11-audit-history.png...");
  await authPage.goto("http://localhost:5173/history", { waitUntil: "networkidle" });
  await authPage.waitForTimeout(1000);
  await authPage.screenshot({ path: path.join(OUTPUT_DIR, "11-audit-history.png"), fullPage: false });

  console.log("Capturing 12-preferences.png...");
  await authPage.goto("http://localhost:5173/preferences", { waitUntil: "networkidle" });
  await authPage.waitForTimeout(1000);
  await authPage.screenshot({ path: path.join(OUTPUT_DIR, "12-preferences.png"), fullPage: false });

  // Mobile Views
  const mobileAuthContext = await browser.newContext({
    viewport: { width: 390, height: 844 },
    deviceScaleFactor: 2,
    isMobile: true,
  });
  const mobileAuthPage = await mobileAuthContext.newPage();
  // Reuse storage / login
  await mobileAuthPage.goto("http://localhost:5173/login", { waitUntil: "networkidle" });
  const mobileGoogleBtn = mobileAuthPage.getByRole("button", { name: "Continue with Google (Gmail)" });
  if (await mobileGoogleBtn.isVisible()) {
    await mobileGoogleBtn.click();
    await mobileAuthPage.waitForTimeout(400);
    const mobileChandu = mobileAuthPage.getByRole("button", { name: /chandu@gmail\.com/i });
    if (await mobileChandu.isVisible()) {
      await mobileChandu.click();
    }
    await mobileAuthPage.waitForURL("http://localhost:5173/", { timeout: 10000 });
  }
  await mobileAuthPage.waitForTimeout(800);
  console.log("Capturing 14-dashboard-mobile.png...");
  await mobileAuthPage.screenshot({ path: path.join(OUTPUT_DIR, "14-dashboard-mobile.png"), fullPage: false });

  console.log("Capturing 15-stock-bajfinance-mobile.png...");
  await mobileAuthPage.goto("http://localhost:5173/stocks/BAJFINANCE", { waitUntil: "networkidle" });
  await mobileAuthPage.waitForTimeout(1000);
  await mobileAuthPage.screenshot({ path: path.join(OUTPUT_DIR, "15-stock-bajfinance-mobile.png"), fullPage: false });

  await mobileAuthContext.close();
  await authContext.close();
  await browser.close();

  console.log("All screenshots successfully captured!");
}

capture().catch((err) => {
  console.error("Screenshot capture failed:", err);
  process.exit(1);
});

