// Render check: opens the real app in a headless Chrome, signs in, and checks that every chart draws with the data.
// It fails on a chart that is blank, a point outside the axes, a console error, or a missing Simple / Detailed difference.
//
//   npm run check:render                      (needs the app running; default http://localhost:5173)
//   CHECK_BASE_URL=http://localhost:5190 npm run check:render
//   CHECK_EMAIL=you@example.com CHECK_PASSWORD=... npm run check:render   (optional; otherwise a local check account is made)
//   CHECK_SCENARIOS=compare npm run check:render   (compare | stock | watchlist | all; default compare)
//   CHROME_PATH="C:/Program Files/Google/Chrome/Application/chrome.exe"   (optional; Chrome or Edge is found automatically)
//   CHECK_SHOTS=./check-output  (screenshots are written here; default check-output)
import { mkdirSync, existsSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { chromium } from 'playwright-core'

const BASE = (process.env.CHECK_BASE_URL || 'http://localhost:5173').replace(/\/$/, '')
const SHOTS = resolve(process.env.CHECK_SHOTS || 'check-output')
const EMAIL = process.env.CHECK_EMAIL || 'render-check@example.com'
const PASSWORD = process.env.CHECK_PASSWORD || 'RenderCheck-2026!'
const CHROME_CANDIDATES = [
  process.env.CHROME_PATH,
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  '/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser',
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
].filter(Boolean)

const SCENARIOS = {
  compare: [
    { name: 'NSE 2 stocks 3 months', url: '/compare?tickers=INFY,TCS&market=NSE&period=3M' },
    { name: 'NASDAQ 3 stocks 6 months', url: '/compare?tickers=AAPL,MSFT,NVDA&market=NASDAQ&period=6M' },
    { name: 'NSE 6 stocks 1 year', url: '/compare?tickers=INFY,TCS,WIPRO,HCLTECH,TECHM,LTIM&market=NSE&period=1Y' },
  ],
  stock: [
    { name: 'INFY stock page', url: '/stock/NSE/INFY' },
  ],
  watchlist: [
    { name: 'Watchlist', url: '/watchlist' },
  ],
}
const which = process.env.CHECK_SCENARIOS || 'compare'
const scenarios = which === 'all' ? Object.values(SCENARIOS).flat() : SCENARIOS[which] || SCENARIOS.compare
const VIEWS = ['simple', 'detailed']
const WIDTHS = [{ label: 'desktop', width: 1400, height: 1000 }, { label: 'mobile', width: 390, height: 844 }]

const failures = []
const notes = []
const fail = (where, msg) => failures.push(`${where}: ${msg}`)

function findChrome() {
  const hit = CHROME_CANDIDATES.find((p) => existsSync(p))
  if (!hit) throw new Error('No Chrome or Edge found. Set CHROME_PATH to a Chromium-based browser.')
  return hit
}

// Everything a chart needs to be "drawn": Plotly ran, the figure has traces, and every data point lies inside the axes
async function inspectCharts(page) {
  return page.evaluate(() => {
    const out = []
    document.querySelectorAll('[data-chart-block]').forEach((block) => {
      const title = block.getAttribute('data-chart-block')
      const unavailable = block.querySelector('[data-unavailable]')
      const gd = block.querySelector('.js-plotly-plot') // every Plotly figure gets this class once it has drawn
      const svg = gd?.querySelector('svg.main-svg')
      const rect = (gd || block).getBoundingClientRect()
      const traces = gd?.data || []
      const fl = gd?._fullLayout
      const points = []
      traces.forEach((t) => {
        if (t.type === 'scatter' && t.x && t.y) t.x.forEach((x, i) => points.push([x, t.y[i]]))
      })
      const inside = (v, r) => !r || (v >= Math.min(...r) - 1e-9 && v <= Math.max(...r) + 1e-9)
      const xr = fl?.xaxis?.range
      const yr = fl?.yaxis?.range
      const outside = points.filter(([x, y]) => (typeof x === 'number' && !inside(x, xr)) || (typeof y === 'number' && !inside(y, yr))).length
      // A visual drawn in HTML (bars, tiles) has no Plotly figure: it counts as drawn when it has size and content
      const html = !gd && !unavailable
      out.push({
        title,
        unavailable: unavailable ? unavailable.innerText.slice(0, 160) : null,
        html,
        drawn: html ? rect.height > 40 && block.innerText.trim().length > 0 : !!svg && rect.height > 0,
        height: Math.round(rect.height),
        traces: traces.length,
        points: points.length,
        pointsOutsideAxes: outside,
        hasMeans: !!block.querySelector('[data-means]'),
        text: block.innerText.slice(0, 200),
      })
    })
    return out
  })
}

async function signIn(context) {
  const page = await context.newPage()
  const res = await page.request.post(`${BASE}/api/auth/login`, { data: { email: EMAIL, password: PASSWORD } })
  if (res.status() !== 200) {
    const reg = await page.request.post(`${BASE}/api/auth/register`, { data: { full_name: 'Render Check', email: EMAIL, password: PASSWORD, confirm_password: PASSWORD } })
    if (reg.status() !== 201 && reg.status() !== 409) throw new Error(`could not sign in or register (${reg.status()})`)
    const again = await page.request.post(`${BASE}/api/auth/login`, { data: { email: EMAIL, password: PASSWORD } })
    if (again.status() !== 200) throw new Error(`sign-in failed (${again.status()}); set CHECK_EMAIL and CHECK_PASSWORD`)
  }
  await page.close()
}

async function checkPage(page, sc, view, width) {
  const where = `${sc.name} · ${view} · ${width.label}`
  const errors = []
  const onConsole = (m) => { if (m.type() === 'error') errors.push(m.text()) }
  const onPageError = (e) => errors.push(`page error: ${e.message}`)
  page.on('console', onConsole)
  page.on('pageerror', onPageError)
  await page.setViewportSize({ width: width.width, height: width.height })
  await page.goto(`${BASE}${sc.url}`, { waitUntil: 'networkidle' })
  if (view === 'detailed') {
    const btn = page.getByRole('button', { name: 'Detailed', exact: true }).first()
    if (await btn.count()) await btn.click()
  } else {
    const btn = page.getByRole('button', { name: 'Simple', exact: true }).first()
    if (await btn.count()) await btn.click()
  }
  await page.waitForFunction(() => document.querySelectorAll('[data-chart-block]').length > 0 || document.body.innerText.length > 0, null, { timeout: 15000 })
  await page.waitForTimeout(3500) // Plotly draws after its lazy load and the first transition
  const charts = await inspectCharts(page)
  const shot = join(SHOTS, `${sc.name.replace(/[^\w]+/g, '_').toLowerCase()}_${view}_${width.label}.png`)
  await page.screenshot({ path: shot, fullPage: true })
  notes.push(`${where}: ${charts.length} charts, screenshot ${shot}`)

  for (const c of charts) {
    if (c.unavailable) { notes.push(`${where}: "${c.title}" not available - ${c.unavailable}`); continue }
    if (!c.drawn) fail(where, `"${c.title}" did not draw (height ${c.height}px)`)
    if (c.height < 150) fail(where, `"${c.title}" is only ${c.height}px tall`)
    if (!c.html && c.traces === 0) fail(where, `"${c.title}" has no data traces`)
    if (!c.html && c.pointsOutsideAxes > 0) fail(where, `"${c.title}" has ${c.pointsOutsideAxes} point(s) outside the axes`)
    if (view === 'simple' && !c.hasMeans && !/Risk and return|Side by side|In plain/.test(c.title)) fail(where, `"${c.title}" has no "What this means" line in Simple`)
  }
  const riskChart = charts.find((c) => c.title === 'Risk vs return')
  if (riskChart && !riskChart.unavailable && riskChart.points < 2) fail(where, 'risk vs return shows fewer than 2 stocks')

  const body = await page.evaluate(() => document.body.innerText)
  if (!sc.url.startsWith('/compare')) {
    if (errors.length) fail(where, `console errors: ${errors.slice(0, 3).join(' | ')}`)
    page.off('console', onConsole)
    page.off('pageerror', onPageError)
    return
  }
  if (view === 'simple') {
    if (!(await page.locator('[data-plain-words]').count())) fail(where, 'Simple view has no "In plain words" card')
    if (!(await page.locator('[data-compact-table]').count())) fail(where, 'Simple view has no compact table')
    if (/\bRSI\b|MACD/.test(await page.locator('[data-compact-table]').innerText().catch(() => ''))) fail(where, 'Simple table still shows RSI or MACD')
  } else {
    if (!charts.some((c) => c.title.startsWith('Rolling 20-day volatility'))) fail(where, 'Detailed view has no rolling volatility chart')
    if (!/beta against the market index/i.test(body)) fail(where, 'Detailed view has no beta table')
    if (!(await page.locator('[data-correlation]').count())) fail(where, 'Detailed view has no correlation table')
  }
  if (errors.length) fail(where, `console errors: ${errors.slice(0, 3).join(' | ')}`)
  page.off('console', onConsole)
  page.off('pageerror', onPageError)
}

// The watchlist check needs a saved stock: add INFY from its stock page if the list is empty (the button is idempotent)
async function ensureWatchlistStock(page) {
  await page.goto(`${BASE}/stock/NSE/INFY`, { waitUntil: 'networkidle' })
  const btn = page.getByRole('button', { name: /Add to watchlist|In watchlist/ }).first()
  await btn.waitFor({ timeout: 15000 })
  if ((await btn.innerText()).includes('Add to watchlist')) {
    await btn.click()
    await page.getByRole('button', { name: 'In watchlist' }).first().waitFor({ timeout: 15000 })
  }
}

async function main() {
  mkdirSync(SHOTS, { recursive: true })
  const browser = await chromium.launch({ executablePath: findChrome(), headless: true })
  const context = await browser.newContext()
  await signIn(context)
  const page = await context.newPage()
  if (scenarios.some((sc) => sc.url.startsWith('/watchlist'))) await ensureWatchlistStock(page)
  for (const sc of scenarios) {
    for (const width of WIDTHS) {
      for (const view of VIEWS) await checkPage(page, sc, view, width)
    }
  }
  await browser.close()
  console.log(notes.join('\n'))
  if (failures.length) {
    console.error(`\n${failures.length} render check failure(s):\n- ${failures.join('\n- ')}`)
    process.exit(1)
  }
  console.log('\nrender check passed')
}

main().catch((e) => {
  console.error(`render check could not run: ${e.message}`)
  process.exit(2)
})
