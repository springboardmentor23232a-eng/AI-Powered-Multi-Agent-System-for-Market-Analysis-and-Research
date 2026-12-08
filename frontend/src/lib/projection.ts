export interface PriceProjection {
  modelName: string;
  currentHoldingPrice: number;
  lastDate: string;
  horizonDays: number;
  annualizedVolPct: number;
  futureDates: string[];
  medianPath: number[];
  upper1Sigma: number[];
  lower1Sigma: number[];
  upper2Sigma: number[];
  lower2Sigma: number[];
  holdingLine: number[];
  projectedEndPrice: number;
  projectedChangePct: number;
  regimeLabel: "Stressed Regime" | "Normal Regime";
  regimeScore: number;
}

function nextBusinessDays(startIso: string, count: number): string[] {
  const out: string[] = [];
  const d = new Date(`${startIso.slice(0, 10)}T00:00:00Z`);
  if (Number.isNaN(d.getTime())) {
    for (let i = 1; i <= count; i += 1) out.push(`+${i}D`);
    return out;
  }
  while (out.length < count) {
    d.setUTCDate(d.getUTCDate() + 1);
    const day = d.getUTCDay();
    if (day !== 0 && day !== 6) {
      out.push(d.toISOString().slice(0, 10));
    }
  }
  return out;
}

/** Solve small linear system A x = b via Gaussian elimination with partial pivoting. */
function solveLinearSystem(A: number[][], b: number[]): number[] {
  const n = b.length;
  const M = A.map((row, i) => [...row, b[i]]);
  for (let col = 0; col < n; col += 1) {
    let pivot = col;
    for (let r = col + 1; r < n; r += 1) {
      if (Math.abs(M[r][col]) > Math.abs(M[pivot][col])) pivot = r;
    }
    [M[col], M[pivot]] = [M[pivot], M[col]];
    const diag = M[col][col];
    if (Math.abs(diag) < 1e-12) continue;
    for (let j = col; j <= n; j += 1) M[col][j] /= diag;
    for (let r = 0; r < n; r += 1) {
      if (r === col) continue;
      const factor = M[r][col];
      for (let j = col; j <= n; j += 1) M[r][j] -= factor * M[col][j];
    }
  }
  return M.map((row) => (Number.isFinite(row[n]) ? row[n] : 0));
}

/** Fit L2-regularized Ridge Regression on causal technical features -> next-day log return. */
function fitCausalRidgeStep(closes: number[]): { predictedDailyReturn: number; dailyVol: number; modelName: string } {
  const n = closes.length;
  const logReturns: number[] = [0];
  for (let i = 1; i < n; i += 1) {
    const prev = closes[i - 1];
    const curr = closes[i];
    logReturns.push(prev > 0 && curr > 0 ? Math.log(curr / prev) : 0);
  }

  const tailRets = logReturns.slice(-Math.min(n - 1, 60));
  const meanRet = tailRets.reduce((a, b) => a + b, 0) / Math.max(tailRets.length, 1);
  const variance =
    tailRets.length > 1
      ? tailRets.reduce((acc, r) => acc + (r - meanRet) ** 2, 0) / (tailRets.length - 1)
      : 0;
  const sampleDailyVol = Math.sqrt(Math.max(variance, 0));

  // Build causal feature matrix from trailing up to 120 sessions where 20-day lookback exists
  const startIdx = Math.max(20, n - 140);
  const X: number[][] = [];
  const y: number[] = [];

  const featuresAt = (idx: number): number[] => {
    const c = closes[idx];
    const c5 = closes[idx - 5];
    const c20 = closes[idx - 20];
    const r5 = c5 > 0 ? Math.log(c / c5) : 0;
    const r20 = c20 > 0 ? Math.log(c / c20) : 0;
    const sma20 = closes.slice(idx - 19, idx + 1).reduce((a, b) => a + b, 0) / 20;
    const distSma20 = sma20 > 0 ? (c - sma20) / sma20 : 0;
    const win = logReturns.slice(idx - 19, idx + 1);
    const wMean = win.reduce((a, b) => a + b, 0) / win.length;
    const vol20 = Math.sqrt(win.reduce((a, r) => a + (r - wMean) ** 2, 0) / Math.max(win.length - 1, 1));
    return [r5, r20, distSma20, vol20];
  };

  for (let t = startIdx; t < n - 1; t += 1) {
    X.push(featuresAt(t));
    y.push(logReturns[t + 1]);
  }

  if (X.length < 25) {
    return { predictedDailyReturn: meanRet, dailyVol: sampleDailyVol, modelName: "EWMA Drift" };
  }

  // Standardize features (mean 0, std 1) + intercept column
  const d = 4;
  const means = Array(d).fill(0);
  const stds = Array(d).fill(1);
  for (let j = 0; j < d; j += 1) {
    means[j] = X.reduce((acc, row) => acc + row[j], 0) / X.length;
    const v = X.reduce((acc, row) => acc + (row[j] - means[j]) ** 2, 0) / Math.max(X.length - 1, 1);
    stds[j] = Math.max(Math.sqrt(v), 1e-6);
  }

  const Xs = X.map((row) => [1, ...row.map((val, j) => (val - means[j]) / stds[j])]);
  const p = d + 1;
  const lambda = 25.0; // Strong L2 shrinkage prevents overfitting noisy daily returns
  const XtX: number[][] = Array.from({ length: p }, () => Array(p).fill(0));
  const Xty: number[] = Array(p).fill(0);

  for (let i = 0; i < Xs.length; i += 1) {
    for (let j = 0; j < p; j += 1) {
      Xty[j] += Xs[i][j] * y[i];
      for (let k = 0; k < p; k += 1) {
        XtX[j][k] += Xs[i][j] * Xs[i][k];
      }
    }
  }
  for (let j = 1; j < p; j += 1) XtX[j][j] += lambda;

  const w = solveLinearSystem(XtX, Xty);
  const currFeat = featuresAt(n - 1);
  const currStd = [1, ...currFeat.map((val, j) => (val - means[j]) / stds[j])];
  const rawPred = currStd.reduce((acc, val, j) => acc + val * w[j], 0);
  // Clamp daily predicted log-return to +/- 0.35% per day so multi-step cones stay realistic
  const clampedPred = Math.max(-0.0035, Math.min(0.0035, rawPred));

  return {
    predictedDailyReturn: clampedPred,
    dailyVol: sampleDailyVol,
    modelName: "Ridge ML (Causal 4-Feature)",
  };
}

export function computePriceProjection(
  dates: string[],
  closes: number[],
  horizonDays = 20,
  annualVol?: number | null,
): PriceProjection | null {
  if (dates.length < 2 || closes.length < 2 || dates.length !== closes.length) return null;
  const lastClose = closes[closes.length - 1];
  const lastDate = dates[dates.length - 1];
  if (!Number.isFinite(lastClose) || lastClose <= 0) return null;

  const { predictedDailyReturn, dailyVol: sampleDailyVol, modelName } = fitCausalRidgeStep(closes);
  const dailyVol =
    annualVol != null && Number.isFinite(annualVol) && annualVol > 0
      ? annualVol / Math.sqrt(252)
      : sampleDailyVol;

  const fwdDates = nextBusinessDays(lastDate, horizonDays);
  const futureDates = [lastDate, ...fwdDates];
  const medianPath = [lastClose];
  const upper1Sigma = [lastClose];
  const lower1Sigma = [lastClose];
  const upper2Sigma = [lastClose];
  const lower2Sigma = [lastClose];
  const holdingLine = [lastClose];

  for (let h = 1; h <= horizonDays; h += 1) {
    // Exponentially damp multi-step drift over horizon so long horizons revert smoothly
    const effectiveDrift = predictedDailyReturn * (1 - Math.exp(-0.08 * h)) / 0.08;
    const sigmaH = dailyVol * Math.sqrt(h);
    medianPath.push(Number((lastClose * Math.exp(effectiveDrift)).toFixed(2)));
    upper1Sigma.push(Number((lastClose * Math.exp(effectiveDrift + sigmaH)).toFixed(2)));
    lower1Sigma.push(Number((lastClose * Math.exp(effectiveDrift - sigmaH)).toFixed(2)));
    upper2Sigma.push(Number((lastClose * Math.exp(effectiveDrift + 2 * sigmaH)).toFixed(2)));
    lower2Sigma.push(Number((lastClose * Math.exp(effectiveDrift - 2 * sigmaH)).toFixed(2)));
    holdingLine.push(Number(lastClose.toFixed(2)));
  }

  const projectedEndPrice = medianPath[medianPath.length - 1];
  const projectedChangePct = Number((((projectedEndPrice - lastClose) / lastClose) * 100).toFixed(2));

  // Classify completed-window technical regime (trailing 20d vol vs 120d baseline & 20d momentum)
  const logRets: number[] = [];
  for (let i = 1; i < closes.length; i += 1) {
    if (closes[i - 1] > 0 && closes[i] > 0) logRets.push(Math.log(closes[i] / closes[i - 1]));
  }
  const baseWin = logRets.slice(-Math.min(logRets.length, 120));
  const baseMean = baseWin.reduce((a, b) => a + b, 0) / Math.max(baseWin.length, 1);
  const baseVol = Math.sqrt(baseWin.reduce((a, r) => a + (r - baseMean) ** 2, 0) / Math.max(baseWin.length - 1, 1));
  const r20 = closes.length > 20 && closes[closes.length - 21] > 0 ? Math.log(lastClose / closes[closes.length - 21]) : 0;
  const volRatio = baseVol > 1e-6 ? sampleDailyVol / baseVol : 1.0;
  const regimeScore = Number((volRatio - 1.0 - r20 * 4.0).toFixed(2));
  const regimeLabel: "Stressed Regime" | "Normal Regime" =
    volRatio > 1.25 && r20 < 0 ? "Stressed Regime" : "Normal Regime";

  return {
    modelName,
    currentHoldingPrice: Number(lastClose.toFixed(2)),
    lastDate,
    horizonDays,
    annualizedVolPct: Number((dailyVol * Math.sqrt(252) * 100).toFixed(2)),
    futureDates,
    medianPath,
    upper1Sigma,
    lower1Sigma,
    upper2Sigma,
    lower2Sigma,
    holdingLine,
    projectedEndPrice,
    projectedChangePct,
    regimeLabel,
    regimeScore,
  };
}
