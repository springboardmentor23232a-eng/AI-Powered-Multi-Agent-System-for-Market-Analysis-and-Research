/**
 * Shared SAI ANALYSIS PDF Report Generator
 * Dynamically loads jsPDF + jspdf-autotable on demand.
 * Supports branding, metadata, multi-page wrapped text, KPI tables,
 * multi-page data tables with repeating headers, embedded SVG chart images,
 * source attributions, warnings/limitations, and consistent page numbers.
 * Never fabricates missing values.
 */

function isChartSvg(svgEl) {
  if (!svgEl || svgEl.tagName?.toLowerCase() !== 'svg') return false;
  if (svgEl.classList?.contains('lucide')) return false;
  const rect = svgEl.getBoundingClientRect?.();
  if (!rect || rect.width < 150 || rect.height < 80) return false;
  return true;
}

export async function svgToPngDataUrl(svgEl, targetWidth = 960) {
  if (!svgEl || typeof window === 'undefined' || typeof document === 'undefined') return null;
  try {
    const rect = svgEl.getBoundingClientRect?.();
    const viewBox = svgEl.getAttribute('viewBox');
    let srcW = 0;
    let srcH = 0;
    if (viewBox) {
      const parts = viewBox.split(/[\s,]+/).map(Number);
      if (parts.length === 4 && parts[2] > 0 && parts[3] > 0) {
        srcW = parts[2];
        srcH = parts[3];
      }
    }
    if ((srcW < 120 || srcH < 60) && rect && rect.width >= 120 && rect.height >= 60) {
      srcW = Math.round(rect.width);
      srcH = Math.round(rect.height);
    }
    // Reject tiny UI icons instead of upscaling 24x24 / 48x48 placeholders
    if (srcW < 120 || srcH < 60) {
      return null;
    }

    const clone = svgEl.cloneNode(true);
    if (!viewBox) {
      clone.setAttribute('viewBox', `0 0 ${srcW} ${srcH}`);
    }
    clone.setAttribute('width', String(srcW));
    clone.setAttribute('height', String(srcH));
    if (!clone.style.fontFamily) {
      clone.style.fontFamily = 'Inter, system-ui, -apple-system, sans-serif';
    }
    const xml = new XMLSerializer().serializeToString(clone);
    const svgBlob = new Blob([xml], { type: 'image/svg+xml;charset=utf-8' });
    const url = URL.createObjectURL(svgBlob);

    const scale = Math.max(2, Math.min(3, Math.max(targetWidth, 1100) / srcW));
    const outW = Math.round(srcW * scale);
    const outH = Math.round(srcH * scale);

    const dataUrl = await new Promise((resolve) => {
      const img = new Image();
      img.onload = () => {
        const canvas = document.createElement('canvas');
        canvas.width = outW;
        canvas.height = outH;
        const ctx = canvas.getContext('2d');
        if (!ctx) {
          URL.revokeObjectURL(url);
          resolve(null);
          return;
        }
        ctx.fillStyle = '#ffffff';
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
        URL.revokeObjectURL(url);
        resolve(canvas.toDataURL('image/png'));
      };
      img.onerror = () => {
        URL.revokeObjectURL(url);
        resolve(null);
      };
      img.src = url;
    });
    return dataUrl;
  } catch {
    return null;
  }
}

/**
 * Renders a crisp high-resolution Canvas 2D grouped bar chart PNG for tabular
 * financial data (e.g. Fundamental Analysis historical & peer charts).
 */
export function renderBarChartDataUrl({
  title = '',
  labels = [],
  series = [],
  width = 1100,
  height = 400,
} = {}) {
  if (typeof document === 'undefined' || !labels.length || !series.length) return null;
  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext('2d');
  if (!ctx) return null;

  ctx.fillStyle = '#ffffff';
  ctx.fillRect(0, 0, width, height);

  const pad = { top: 64, right: 28, bottom: 52, left: 72 };
  const plotW = width - pad.left - pad.right;
  const plotH = height - pad.top - pad.bottom;

  if (title) {
    ctx.fillStyle = '#0f172a';
    ctx.font = 'bold 18px Inter, system-ui, sans-serif';
    ctx.fillText(title, pad.left, 28);
  }

  // Legend
  let legX = pad.left;
  ctx.font = '600 13px Inter, system-ui, sans-serif';
  for (const s of series) {
    ctx.fillStyle = s.color || '#2563eb';
    ctx.fillRect(legX, 40, 12, 12);
    ctx.fillStyle = '#334155';
    ctx.fillText(s.name || '', legX + 18, 51);
    legX += ctx.measureText(s.name || '').width + 40;
  }

  const allVals = series.flatMap((s) => (s.values || []).map((v) => (Number.isFinite(Number(v)) ? Number(v) : 0)));
  const maxVal = Math.max(...allVals, 1);
  const minVal = Math.min(...allVals, 0);
  const range = Math.max(maxVal - minVal, 1e-6);

  // Gridlines & Y ticks
  const steps = 4;
  ctx.font = '12px Inter, system-ui, sans-serif';
  ctx.textAlign = 'right';
  for (let i = 0; i <= steps; i++) {
    const val = minVal + (range * i) / steps;
    const y = pad.top + plotH - ((val - minVal) / range) * plotH;
    ctx.strokeStyle = '#e2e8f0';
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(pad.left, y);
    ctx.lineTo(width - pad.right, y);
    ctx.stroke();

    ctx.fillStyle = '#475569';
    const absV = Math.abs(val);
    const fmt =
      absV >= 1e9 ? `${(val / 1e9).toFixed(1)}B`
      : absV >= 1e6 ? `${(val / 1e6).toFixed(1)}M`
      : absV >= 1e3 ? `${(val / 1e3).toFixed(1)}K`
      : val.toFixed(1);
    ctx.fillText(fmt, pad.left - 10, y + 4);
  }

  const zeroY = pad.top + plotH - ((0 - minVal) / range) * plotH;
  ctx.strokeStyle = '#94a3b8';
  ctx.beginPath();
  ctx.moveTo(pad.left, zeroY);
  ctx.lineTo(width - pad.right, zeroY);
  ctx.stroke();

  const groupW = plotW / labels.length;
  const barGap = 4;
  const maxBarsW = Math.min(groupW * 0.72, series.length * 42);
  const barW = Math.max(8, (maxBarsW - barGap * (series.length - 1)) / series.length);

  ctx.textAlign = 'center';
  labels.forEach((lbl, i) => {
    const groupCenter = pad.left + groupW * (i + 0.5);
    const startX = groupCenter - (series.length * barW + (series.length - 1) * barGap) / 2;

    series.forEach((s, sIdx) => {
      const raw = s.values?.[i];
      if (raw === null || raw === undefined || Number.isNaN(Number(raw))) return;
      const v = Number(raw);
      const valY = pad.top + plotH - ((v - minVal) / range) * plotH;
      const barTop = Math.min(valY, zeroY);
      const barH = Math.max(2, Math.abs(zeroY - valY));
      const bx = startX + sIdx * (barW + barGap);
      ctx.fillStyle = s.color || '#2563eb';
      ctx.fillRect(bx, barTop, barW, barH);
    });

    ctx.fillStyle = '#334155';
    ctx.font = '600 12px Inter, system-ui, sans-serif';
    ctx.fillText(String(lbl).slice(0, 12), groupCenter, height - 20);
  });

  return canvas.toDataURL('image/png');
}

export function flattenObjectToRows(obj, prefix = '') {
  if (!obj || typeof obj !== 'object') return [];
  const rows = [];
  for (const [rawKey, val] of Object.entries(obj)) {
    if (val === null || val === undefined) continue;
    const label = prefix ? `${prefix} • ${rawKey.replace(/_/g, ' ').toUpperCase()}` : rawKey.replace(/_/g, ' ').toUpperCase();
    if (Array.isArray(val)) {
      if (val.length > 0 && typeof val[0] !== 'object') {
        rows.push([label, val.join(', ')]);
      }
      continue;
    }
    if (typeof val === 'object') {
      if ('formatted' in val || 'value' in val) {
        const display = val.formatted ?? (val.value !== null && val.value !== undefined ? String(val.value) : 'Unavailable');
        const status = val.status ? ` (${val.status})` : '';
        rows.push([label, `${display}${status}`]);
      } else {
        rows.push(...flattenObjectToRows(val, rawKey.replace(/_/g, ' ').toUpperCase()));
      }
    } else {
      rows.push([label, String(val)]);
    }
  }
  return rows;
}

export async function collectChartsFromSelectors(selectors = []) {
  if (typeof document === 'undefined' || !Array.isArray(selectors)) return [];
  const results = [];
  const seenEls = new Set();
  for (const item of selectors) {
    const sel = typeof item === 'string' ? item : item?.selector;
    const baseTitle = typeof item === 'string' ? 'Chart Visualization' : item?.title || 'Chart Visualization';
    const all = typeof item === 'object' && Boolean(item?.all);
    if (!sel) continue;
    const matched = Array.from(document.querySelectorAll(sel)).filter((el) => isChartSvg(el) && !seenEls.has(el));
    const els = all ? matched.slice(0, 8) : matched.slice(0, 1);
    for (let idx = 0; idx < els.length; idx++) {
      const svgEl = els[idx];
      seenEls.add(svgEl);
      const dataUrl = await svgToPngDataUrl(svgEl);
      if (!dataUrl) continue;
      const nearbyHeading = svgEl
        .closest('.neu-card, .glass-card, section, [class*="rounded-"]')
        ?.querySelector('h2, h3, h4')
        ?.innerText?.trim();
      const chartTitle =
        els.length > 1
          ? nearbyHeading || `${baseTitle} (${idx + 1})`
          : baseTitle;
      results.push({ title: chartTitle, dataUrl });
    }
  }
  return results;
}

export async function generatePDFReport({
  title = 'SAI ANALYSIS Report',
  subtitle = '',
  sectionName = '',
  ticker = '',
  companyName = '',
  exchange = '',
  period = '',
  dataSource = '',
  executiveSummary = '',
  kpis = [],
  sections = [],
  charts = [],
  chartSelectors = [],
  sources = [],
  warnings = [],
  limitations = '',
  filename,
  save = true,
}) {
  const [{ jsPDF }, { default: autoTable }] = await Promise.all([
    import('jspdf'),
    import('jspdf-autotable'),
  ]);

  const doc = new jsPDF({ orientation: 'portrait', unit: 'pt', format: 'a4' });
  const pageWidth = doc.internal.pageSize.getWidth();
  const pageHeight = doc.internal.pageSize.getHeight();
  const margin = 40;
  const contentWidth = pageWidth - margin * 2;
  const generatedAt = new Date().toLocaleString();

  const ensureSpace = (needed = 60) => {
    if (y + needed > pageHeight - 54) {
      doc.addPage();
      y = 48;
    }
  };

  const drawWrappedText = (text, fontSize = 9.5, color = [51, 65, 85], lineHeight = 13) => {
    doc.setFont('helvetica', 'normal');
    doc.setFontSize(fontSize);
    doc.setTextColor(...color);
    const lines = doc.splitTextToSize(String(text), contentWidth);
    for (const line of lines) {
      ensureSpace(lineHeight + 8);
      doc.text(line, margin, y);
      y += lineHeight;
    }
    y += 8;
  };

  // Header band
  doc.setFillColor(15, 23, 42);
  doc.rect(0, 0, pageWidth, 80, 'F');
  doc.setTextColor(96, 165, 250);
  doc.setFontSize(9.5);
  doc.setFont('helvetica', 'bold');
  doc.text('SAI ANALYSIS  |  MULTI-AGENT STOCK RESEARCH ANALYST', margin, 24);

  doc.setTextColor(255, 255, 255);
  doc.setFontSize(15);
  doc.text(String(title).slice(0, 78), margin, 46);

  const metaParts = [
    ticker && `Ticker: ${ticker}`,
    companyName && companyName !== ticker ? companyName : '',
    exchange && `Exchange: ${exchange}`,
    period && `Period: ${period}`,
    sectionName || subtitle,
  ].filter(Boolean);
  if (metaParts.length > 0) {
    doc.setTextColor(203, 213, 225);
    doc.setFontSize(8.5);
    doc.setFont('helvetica', 'normal');
    doc.text(metaParts.join('  •  ').slice(0, 105), margin, 65);
  }

  let y = 98;

  // Report Metadata Strip
  doc.setTextColor(71, 85, 105);
  doc.setFontSize(8.5);
  const sourceLabel = dataSource ? `  |  Data Source: ${dataSource}` : '';
  doc.text(`Generated: ${generatedAt}${sourceLabel}`, margin, y);
  y += 18;

  // Executive Summary
  if (executiveSummary) {
    ensureSpace(48);
    doc.setTextColor(15, 23, 42);
    doc.setFontSize(11);
    doc.setFont('helvetica', 'bold');
    doc.text('Executive Summary', margin, y);
    y += 14;
    drawWrappedText(executiveSummary);
  }

  // Key Metrics Table
  if (Array.isArray(kpis) && kpis.length > 0) {
    ensureSpace(70);
    doc.setTextColor(15, 23, 42);
    doc.setFontSize(11);
    doc.setFont('helvetica', 'bold');
    doc.text('Key Metrics & Snapshot', margin, y);
    y += 8;
    autoTable(doc, {
      startY: y,
      head: [['Metric', 'Value']],
      body: kpis.map((k) => [
        String(k.label ?? ''),
        k.value === null || k.value === undefined || k.value === '' ? 'Unavailable' : String(k.value),
      ]),
      margin: { left: margin, right: margin },
      showHead: 'everyPage',
      styles: { fontSize: 8.5, cellPadding: 4.5, overflow: 'linebreak' },
      headStyles: { fillColor: [30, 41, 59], textColor: [255, 255, 255] },
      alternateRowStyles: { fillColor: [248, 250, 252] },
    });
    y = doc.lastAutoTable.finalY + 18;
  }

  // Embedded Charts (explicit dataUrls + DOM SVG selectors)
  const domCharts = chartSelectors.length > 0 ? await collectChartsFromSelectors(chartSelectors) : [];
  const allCharts = [...(Array.isArray(charts) ? charts : []), ...domCharts].filter((c) => c?.dataUrl);
  for (const ch of allCharts) {
    let drawWidth = contentWidth;
    let drawHeight = 185;
    try {
      const props = doc.getImageProperties(ch.dataUrl);
      if (!props?.width || !props?.height || props.width < 120 || props.height < 60) {
        continue;
      }
      const aspect = props.height / props.width;
      const maxH = 235;
      drawHeight = Math.round(drawWidth * aspect);
      if (drawHeight > maxH) {
        drawHeight = maxH;
        drawWidth = Math.round(drawHeight / aspect);
      }
    } catch {
      continue;
    }
    const drawX = margin + Math.max(0, (contentWidth - drawWidth) / 2);
    ensureSpace(drawHeight + 36);
    doc.setTextColor(15, 23, 42);
    doc.setFontSize(10.5);
    doc.setFont('helvetica', 'bold');
    doc.text(String(ch.title || 'Chart Visualization'), margin, y);
    y += 10;
    doc.addImage(ch.dataUrl, 'PNG', drawX, y, drawWidth, drawHeight);
    y += drawHeight + 16;
  }

  // Section-specific blocks & tables
  for (const sec of sections) {
    if (!sec) continue;
    ensureSpace(64);
    if (sec.heading) {
      doc.setTextColor(15, 23, 42);
      doc.setFontSize(11);
      doc.setFont('helvetica', 'bold');
      doc.text(String(sec.heading), margin, y);
      y += 14;
    }
    if (sec.text) {
      drawWrappedText(sec.text);
    }
    if (Array.isArray(sec.columns) && Array.isArray(sec.rows) && sec.rows.length > 0) {
      ensureSpace(60);
      autoTable(doc, {
        startY: y,
        head: [sec.columns],
        body: sec.rows.map((r) =>
          r.map((c) => (c === null || c === undefined || c === '' ? 'Unavailable' : String(c)))
        ),
        margin: { left: margin, right: margin },
        showHead: 'everyPage',
        styles: { fontSize: 8, cellPadding: 4, overflow: 'linebreak' },
        headStyles: { fillColor: [30, 41, 59], textColor: [255, 255, 255] },
        alternateRowStyles: { fillColor: [248, 250, 252] },
      });
      y = doc.lastAutoTable.finalY + 16;
    } else if (sec.emptyNote) {
      drawWrappedText(sec.emptyNote, 8.5, [100, 116, 139], 11);
    }
  }

  // Sources Table
  if (Array.isArray(sources) && sources.length > 0) {
    ensureSpace(70);
    doc.setTextColor(15, 23, 42);
    doc.setFontSize(11);
    doc.setFont('helvetica', 'bold');
    doc.text('Data Sources & References', margin, y);
    y += 8;
    autoTable(doc, {
      startY: y,
      head: [['Title / Source', 'Organization', 'Published', 'URL']],
      body: sources.map((s) => [
        String(s.title || s.source || 'Source'),
        String(s.organization || s.source || 'N/A'),
        String(s.published_at || s.date || 'Unavailable'),
        String(s.url || 'Unavailable'),
      ]),
      margin: { left: margin, right: margin },
      showHead: 'everyPage',
      styles: { fontSize: 7.5, cellPadding: 4, overflow: 'linebreak' },
      columnStyles: {
        0: { cellWidth: 165, overflow: 'linebreak' },
        1: { cellWidth: 95, overflow: 'linebreak' },
        2: { cellWidth: 85, overflow: 'linebreak' },
        3: { cellWidth: 170, overflow: 'anywhere' },
      },
      headStyles: { fillColor: [30, 41, 59], textColor: [255, 255, 255] },
      alternateRowStyles: { fillColor: [248, 250, 252] },
    });
    y = doc.lastAutoTable.finalY + 16;
  }

  // Warnings, Limitations & Financial Disclaimer
  const allWarnings = [...(Array.isArray(warnings) ? warnings : []), limitations].filter(Boolean);
  ensureSpace(64);
  doc.setTextColor(15, 23, 42);
  doc.setFontSize(10);
  doc.setFont('helvetica', 'bold');
  doc.text('Limitations & Financial Disclaimer', margin, y);
  y += 12;
  if (allWarnings.length > 0) {
    for (const w of allWarnings) {
      drawWrappedText(`• ${w}`, 8.5, [146, 64, 14], 11);
    }
  }
  drawWrappedText(
    'Disclaimer: Generated by SAI ANALYSIS for informational and research purposes only. Figures reflect retrieved market/regulatory data at the generation timestamp and do not constitute investment advice.',
    8,
    [100, 116, 139],
    10.5
  );

  // Consistent footers & page numbers
  const totalPages = doc.getNumberOfPages();
  for (let i = 1; i <= totalPages; i++) {
    doc.setPage(i);
    doc.setDrawColor(203, 213, 225);
    doc.line(margin, pageHeight - 32, pageWidth - margin, pageHeight - 32);
    doc.setFontSize(8);
    doc.setTextColor(100, 116, 139);
    doc.text(`SAI ANALYSIS • ${title.slice(0, 45)} • ${generatedAt}`, margin, pageHeight - 18);
    doc.text(`Page ${i} of ${totalPages}`, pageWidth - margin - 52, pageHeight - 18);
  }

  const safeTicker = (ticker || 'MARKET').replace(/[^A-Za-z0-9_-]/g, '_');
  const safeSlug = String(title)
    .replace(/[^A-Za-z0-9]+/g, '_')
    .replace(/^_|_$/g, '')
    .slice(0, 45);
  const outName = filename || `SAI_ANALYSIS_${safeTicker}_${safeSlug}.pdf`;
  if (save) {
    doc.save(outName);
  }
  const bytes = doc.output('arraybuffer');
  return { filename: outName, pageCount: totalPages, byteLength: bytes.byteLength };
}
