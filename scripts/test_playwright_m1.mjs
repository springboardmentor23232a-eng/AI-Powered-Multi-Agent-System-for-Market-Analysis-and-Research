import http from "node:http";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { spawn } from "node:child_process";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);

function loadPlaywright() {
  try {
    return require("playwright");
  } catch {
    // Search user's npm cache dynamically
    const npxDir = path.join(os.homedir(), ".npm", "_npx");
    if (fs.existsSync(npxDir)) {
      for (const hash of fs.readdirSync(npxDir)) {
        const candidate = path.join(npxDir, hash, "node_modules", "playwright");
        if (fs.existsSync(candidate)) {
          return require(candidate);
        }
      }
    }
    throw new Error("Playwright not found in node_modules or npm cache.");
  }
}

const { chromium } = loadPlaywright();

const REPO_ROOT = path.resolve(path.dirname(new URL(import.meta.url).pathname), "..");
const BACKEND_PORT = 8001;
const FRONTEND_PORT = 5173;
const PROXY_PORT = 8080;

function sleep(ms) {
  return new Promise((r) => setTimeout(r, ms));
}

// 1. HTTP Same-Origin Proxy Simulator (emulates single-origin routing without TLS: /api/* -> backend, /* -> frontend)
function startProxySimulator() {
  const server = http.createServer((req, res) => {
    let targetPort = FRONTEND_PORT;
    let targetPath = req.url;

    if (req.url.startsWith("/api/")) {
      targetPort = BACKEND_PORT;
      targetPath = req.url.slice(4); // strip /api
    } else if (req.url === "/api") {
      targetPort = BACKEND_PORT;
      targetPath = "/";
    }

    const options = {
      hostname: "127.0.0.1",
      port: targetPort,
      path: targetPath,
      method: req.method,
      headers: { ...req.headers, host: `127.0.0.1:${targetPort}` },
    };

    const proxyReq = http.request(options, (proxyRes) => {
      res.writeHead(proxyRes.statusCode, proxyRes.headers);
      proxyRes.pipe(res, { end: true });
    });

    proxyReq.on("error", (err) => {
      res.writeHead(502, { "Content-Type": "text/plain" });
      res.end(`Proxy Simulator Error: ${err.message}`);
    });

    req.pipe(proxyReq, { end: true });
  });

  return new Promise((resolve) => {
    server.listen(PROXY_PORT, "127.0.0.1", () => {
      console.log(`[HTTP Same-Origin Proxy Simulator] Running on http://127.0.0.1:${PROXY_PORT}`);
      resolve(server);
    });
  });
}

// 2. Health check helper
async function waitForHttp(url, timeoutMs = 25000) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    try {
      const res = await fetch(url);
      if (res.ok || res.status < 500) return true;
    } catch {
      // wait
    }
    await sleep(400);
  }
  throw new Error(`Timeout waiting for ${url}`);
}

async function runScenario(browser, baseUrl, modeName) {
  console.log(`\n========================================================`);
  console.log(`>>> RUNNING SCENARIO: ${modeName} (${baseUrl})`);
  console.log(`========================================================`);

  const context = await browser.newContext({
    baseURL: baseUrl,
    viewport: { width: 1280, height: 800 },
  });
  const page = await context.newPage();

  const timestamp = Date.now();
  const testEmail = `playwright_${timestamp}@example.com`;
  const testPassword = "Password123!";
  const testName = `Playwright User ${timestamp}`;

  // Step 1: Navigate to register
  console.log(`1. Navigating to ${baseUrl}/register...`);
  await page.goto(`${baseUrl}/register`);
  await page.waitForLoadState("networkidle");

  // Step 2: Fill registration form
  console.log(`2. Registering account for ${testEmail}...`);
  await page.fill('input[type="text"]', testName);
  await page.fill('input[type="email"]', testEmail);
  const passwordInputs = await page.$$('input[type="password"]');
  await passwordInputs[0].fill(testPassword);
  await passwordInputs[1].fill(testPassword);

  await page.click('form button.auth-primary');

  // Step 3: Verify registration success message
  console.log("3. Verifying registration success alert...");
  await page.waitForSelector('text="Registration successful. Please sign in."', { timeout: 8000 });
  console.log("   ✓ Success message displayed: 'Registration successful. Please sign in.'");

  // Step 4: Login
  console.log(`4. Logging in as ${testEmail}...`);
  await page.fill('input[type="email"]', testEmail);
  const loginPasswordInputs = await page.$$('input[type="password"]');
  await loginPasswordInputs[0].fill(testPassword);
  await page.click('form button.auth-primary');

  // Step 5: Wait for dashboard to load
  console.log("5. Waiting for authenticated dashboard...");
  await page.waitForSelector('text="Your Recent Research"', { timeout: 10000 });
  console.log("   ✓ Dashboard loaded successfully!");

  // Step 6: Verify Token Storage Security (No tokens in localStorage / sessionStorage)
  console.log("6. Verifying localStorage and sessionStorage contain NO auth tokens...");
  const storageState = await page.evaluate(() => {
    return {
      localStorageToken: localStorage.getItem("veritas_token"),
      sessionStorageToken: sessionStorage.getItem("veritas_token"),
      localStorageKeys: Object.keys(localStorage),
      sessionStorageKeys: Object.keys(sessionStorage),
    };
  });
  console.log("   Storage state:", JSON.stringify(storageState));
  if (storageState.localStorageToken !== null || storageState.sessionStorageToken !== null) {
    throw new Error(`SECURITY VIOLATION: Auth token found in web storage! ${JSON.stringify(storageState)}`);
  }
  console.log("   ✓ CONFIRMED: No auth tokens stored in localStorage or sessionStorage!");

  // Step 7: Verify Cookies
  console.log("7. Verifying HttpOnly access_token and csrf_token cookies...");
  const cookies = await context.cookies();
  const accessCookie = cookies.find((c) => c.name === "access_token");
  const csrfCookie = cookies.find((c) => c.name === "csrf_token");

  if (!accessCookie) throw new Error("Missing access_token cookie!");
  if (!csrfCookie) throw new Error("Missing csrf_token cookie!");
  if (!accessCookie.httpOnly) throw new Error("access_token cookie is NOT HttpOnly!");

  console.log(`   ✓ access_token cookie present (httpOnly: ${accessCookie.httpOnly}, sameSite: ${accessCookie.sameSite})`);
  console.log(`   ✓ csrf_token cookie present (httpOnly: ${csrfCookie.httpOnly}, sameSite: ${csrfCookie.sameSite})`);

  // Step 8: Page Refresh Keeps Session
  console.log("8. Reloading page to verify session persistence across refresh...");
  await page.reload();
  await page.waitForSelector('text="Your Recent Research"', { timeout: 10000 });
  console.log("   ✓ Session successfully maintained across page reload via HttpOnly cookie!");

  // Step 9: Verify Double-Submit CSRF Rejection (Mutating POST without X-CSRF-Token returns 403)
  console.log("9. Testing CSRF enforcement: mutating request without X-CSRF-Token header...");
  const csrfTestResult = await page.evaluate(async (backendPort) => {
    // Send a mutating PUT to /preferences (or /api/preferences) without X-CSRF-Token header
    const targetUrl = window.location.port === "8080" ? "/api/preferences" : `http://127.0.0.1:${backendPort}/preferences`;
    const res = await fetch(targetUrl, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      credentials: "include",
      body: JSON.stringify({ market: "NSE", period: "1y" }),
    });
    return { status: res.status, statusText: res.statusText };
  }, BACKEND_PORT);
  console.log("   CSRF test response without header:", csrfTestResult);
  if (csrfTestResult.status !== 403) {
    throw new Error(`CSRF VULNERABILITY: Expected HTTP 403 Forbidden, got ${csrfTestResult.status}!`);
  }
  console.log("   ✓ CONFIRMED: Mutating request without X-CSRF-Token header correctly rejected with HTTP 403 Forbidden!");

  // Step 10: Logout Clears Cookies
  console.log("10. Logging out...");
  await page.click('button:has-text("Logout")');
  await page.waitForSelector('button:has-text("Sign In")', { timeout: 8000 });

  const cookiesAfterLogout = await context.cookies();
  const accessAfterLogout = cookiesAfterLogout.find((c) => c.name === "access_token");
  if (accessAfterLogout) {
    throw new Error("access_token cookie was NOT cleared upon logout!");
  }
  console.log("   ✓ Cookies cleared on logout!");

  // Step 11: Refresh Shows Login Screen
  console.log("11. Reloading page to confirm session is completely terminated...");
  await page.reload();
  await page.waitForSelector('button:has-text("Sign In")', { timeout: 8000 });
  console.log("   ✓ Page reload correctly renders Login screen!");

  await context.close();
  console.log(`>>> SCENARIO COMPLETED SUCCESSFULLY: ${modeName}\n`);
}

async function main() {
  console.log("================================================================");
  console.log("VERITAS MODULE 1 E2E PLAYWRIGHT VERIFICATION SUITE");
  console.log("================================================================");

  let backendProc = null;
  let frontendProc = null;
  let caddyServer = null;
  let browser = null;

  try {
    // 1. Launch FastAPI Backend
    console.log(`Starting backend uvicorn on port ${BACKEND_PORT}...`);
    backendProc = spawn(
      path.join(REPO_ROOT, ".venv", "bin", "uvicorn"),
      ["app.main:app", "--host", "127.0.0.1", "--port", String(BACKEND_PORT)],
      {
        cwd: path.join(REPO_ROOT, "backend"),
        env: {
          ...process.env,
          PYTHONPATH: path.join(REPO_ROOT, "backend"),
          DATA_PROVIDER: "synthetic",
          NEWS_PROVIDER: "synthetic",
          ENVIRONMENT: "development",
          DATABASE_URL: "postgresql+psycopg2://@/veritas_test?host=/tmp&port=5433",
        },
        stdio: "inherit",
      }
    );

    // 2. Launch Vite Frontend Dev Server
    console.log("Starting frontend dev server on port 5173...");
    frontendProc = spawn(
      "npm",
      ["run", "dev", "--", "--host", "127.0.0.1", "--port", "5173"],
      {
        cwd: path.join(REPO_ROOT, "frontend"),
        stdio: "inherit",
      }
    );

    // 3. Start HTTP Same-Origin Proxy Simulator
    caddyServer = await startProxySimulator();

    // 4. Wait for servers
    console.log("Waiting for backend & frontend services to be healthy...");
    await waitForHttp(`http://127.0.0.1:${BACKEND_PORT}/health`);
    console.log("Backend is UP!");
    await waitForHttp(`http://127.0.0.1:${FRONTEND_PORT}`);
    console.log("Frontend is UP!");

    // 5. Launch Playwright
    console.log("Launching Headless Chromium via Playwright...");
    browser = await chromium.launch({
      headless: true,
      args: ["--no-sandbox", "--disable-setuid-sandbox"],
    });
    console.log(`Browser launched! Version: ${browser.version()}`);

    // Run Scenario 1: Dev Setup (http://127.0.0.1:5173 cross-origin to http://127.0.0.1:8001 with CORS)
    await runScenario(browser, `http://127.0.0.1:${FRONTEND_PORT}`, "Dev Setup (Port 5173 with CORS)");

    // Run Scenario 2: HTTP Same-Origin Proxy Simulator (http://127.0.0.1:8080 routing /api/* to backend without TLS)
    await runScenario(browser, `http://127.0.0.1:${PROXY_PORT}`, "HTTP Same-Origin Proxy Simulator (Port 8080, unencrypted dev proxy)");

    console.log("================================================================");
    console.log("ALL PLAYWRIGHT SCENARIOS PASSED WITH ZERO FAILURES!");
    console.log("================================================================");
  } finally {
    if (browser) await browser.close();
    if (caddyServer) caddyServer.close();
    if (frontendProc) {
      frontendProc.kill("SIGTERM");
    }
    if (backendProc) {
      backendProc.kill("SIGTERM");
    }
    // ensure child processes terminated
    await sleep(1000);
  }
}

main().catch((err) => {
  console.error("\nFATAL ERROR IN PLAYWRIGHT TEST SUITE:", err);
  process.exit(1);
});
