import React, { useState, useEffect, useCallback } from 'react';
import {
  LayoutGrid,
  Star,
  Clock,
  Trash2,
  TrendingUp,
  FolderPlus,
  FileText,
  Sparkles,
  ExternalLink,
  X,
  CheckCircle2,
  AlertCircle,
  AlertTriangle,
  Calendar,
  Globe,
  Loader2,
  SlidersHorizontal,
  Check,
  Activity,
  Download,
  FileDown,
  Database
} from 'lucide-react';
import Navbar from '../components/Navbar';
import StockSearch from '../components/StockSearch';
import AgentCard from '../components/AgentCard';
import StockAnalyticsHub from '../components/StockAnalyticsHub';
import StructuredReportViewer from '../components/StructuredReportViewer';
import FundamentalAnalysisModal from '../components/FundamentalAnalysisModal';
import TechnicalAnalysisModal from '../components/TechnicalAnalysisModal';
import NewsSentimentModal from '../components/NewsSentimentModal';
import RiskAnalysisModal from '../components/RiskAnalysisModal';
import { jsPDF } from 'jspdf';
import html2canvas from 'html2canvas';
import { useAuth } from '../context/AuthContext';
import { dashboardService } from '../services/api';

export const Dashboard = () => {
  const { user } = useAuth();
  const [watchlist, setWatchlist] = useState([]);
  const [watchlists, setWatchlists] = useState([]);
  const [activeWatchlistId, setActiveWatchlistId] = useState(null);
  const [newWatchlistName, setNewWatchlistName] = useState('');
  const [showNewWatchlistInput, setShowNewWatchlistInput] = useState(false);
  const [recentResearch, setRecentResearch] = useState([]);
  const [loadingWatchlist, setLoadingWatchlist] = useState(false);
  const [loadingResearch, setLoadingResearch] = useState(false);

  // User Preferences State
  const [preferences, setPreferences] = useState({
    preferred_market: 'NSE',
    preferred_period: '6 Months',
  });
  const [savingPreferences, setSavingPreferences] = useState(false);
  const [prefSavedMessage, setPrefSavedMessage] = useState('');

  // Modal states
  const [isResearchModalOpen, setIsResearchModalOpen] = useState(false);
  const [isReportModalOpen, setIsReportModalOpen] = useState(false);
  const [isFundamentalModalOpen, setIsFundamentalModalOpen] = useState(false);
  const [fundamentalTicker, setFundamentalTicker] = useState('INFY.NS');
  const [isTechnicalModalOpen, setIsTechnicalModalOpen] = useState(false);
  const [technicalTicker, setTechnicalTicker] = useState('INFY.NS');
  const [isNewsModalOpen, setIsNewsModalOpen] = useState(false);
  const [newsTicker, setNewsTicker] = useState('INFY.NS');
  const [isRiskModalOpen, setIsRiskModalOpen] = useState(false);
  const [riskTicker, setRiskTicker] = useState('INFY.NS');
  const [selectedTask, setSelectedTask] = useState(null);
  const [activeReport, setActiveReport] = useState(null);
  const [previousReport, setPreviousReport] = useState(null);
  const [loadingReport, setLoadingReport] = useState(false);
  const [launchingResearch, setLaunchingResearch] = useState(false);

  // Module 7: Live LangGraph Supervisor Orchestration Popup state
  const [isOrchestrationOpen, setIsOrchestrationOpen] = useState(false);
  const [orchPhase, setOrchPhase] = useState('running'); // 'running' | 'completed' | 'error'
  const [orchElapsed, setOrchElapsed] = useState(0);
  const [orchStepIdx, setOrchStepIdx] = useState(0);
  const [orchTask, setOrchTask] = useState(null);
  const [orchReport, setOrchReport] = useState(null);
  const [orchError, setOrchError] = useState(null);

  // Module 8: Customizable Report Export Checklist (Sections 7 & 8 are ALWAYS locked checked)
  const EXPORT_SECTION_ITEMS = [
    { key: 1, label: '1. Company Overview', tag: 'Factual Data', locked: false },
    { key: 2, label: '2. Fundamental Analysis', tag: 'Calculated + AI', locked: false },
    { key: 3, label: '3. Technical Analysis', tag: 'Calculated + AI', locked: false },
    { key: 4, label: '4. News and Sentiment Summary', tag: 'Factual + AI', locked: false },
    { key: 5, label: '5. Risk Assessment', tag: 'Calculated + AI', locked: false },
    { key: 6, label: '6. Conflicting Findings', tag: 'AI Interpretation', locked: false },
    { key: 'charts', label: 'Embedded Agent Graphs & Charts', tag: 'Visuals', locked: false },
    { key: 7, label: '7. Supporting Source Links and Timestamps', tag: 'Required', locked: true },
    { key: 8, label: '8. Data Limitations and Uncertainty', tag: 'Required', locked: true },
  ];
  const [isExportModalOpen, setIsExportModalOpen] = useState(false);
  const [exportFormat, setExportFormat] = useState('pdf'); // 'pdf' | 'markdown'
  const [selectedExportSections, setSelectedExportSections] = useState(() => {
    const defaults = { 1: true, 2: true, 3: true, 4: true, 5: true, 6: true, charts: true, 7: true, 8: true };
    try {
      const saved = localStorage.getItem('export_checklist_prefs');
      if (saved) return { ...defaults, ...JSON.parse(saved), 7: true, 8: true };
    } catch {}
    return defaults;
  });

  const openExportChecklist = (format) => {
    setExportFormat(format);
    setSelectedExportSections((prev) => ({ ...prev, 7: true, 8: true }));
    setIsExportModalOpen(true);
  };

  const toggleExportSection = (key) => {
    // Sections 7 and 8 must remain permanently checked even if user clicks them
    if (key === 7 || key === 8) return;
    setSelectedExportSections((prev) => {
      const next = { ...prev, [key]: !prev[key], 7: true, 8: true };
      try { localStorage.setItem('export_checklist_prefs', JSON.stringify(next)); } catch {}
      return next;
    });
  };

  const setAllOptionalExportSections = (checked) => {
    const next = {
      1: checked,
      2: checked,
      3: checked,
      4: checked,
      5: checked,
      6: checked,
      charts: checked,
      7: true,
      8: true,
    };
    setSelectedExportSections(next);
    try { localStorage.setItem('export_checklist_prefs', JSON.stringify(next)); } catch {}
  };

  const handleConfirmExport = async () => {
    const safeSelection = { ...selectedExportSections, 7: true, 8: true };
    setIsExportModalOpen(false);
    if (exportFormat === 'pdf') {
      await handleDownloadPDF(safeSelection);
    } else {
      handleDownloadMarkdown(safeSelection);
    }
  };

  const handleDownloadPDF = async (sectionFilter = null) => {
    if (!activeReport) return;
    const includeMap = sectionFilter
      ? { ...sectionFilter, 7: true, 8: true }
      : { 1: true, 2: true, 3: true, 4: true, 5: true, 6: true, charts: true, 7: true, 8: true };
    try {
      const doc = new jsPDF({
        orientation: 'portrait',
        unit: 'pt',
        format: 'a4'
      });

      const pageWidth = doc.internal.pageSize.getWidth();
      const pageHeight = doc.internal.pageSize.getHeight();
      const margin = 44;
      const contentWidth = pageWidth - margin * 2;
      const bulletIndent = 16;
      const textPaddingRight = 12;
      const bulletTextWidth = contentWidth - bulletIndent - textPaddingRight;
      let y = margin;

      // Robust sanitizer for typography, currency symbols, and emojis
      const cleanText = (str) => {
        if (!str) return '';
        return str
          .replace(/\[COMING SOON\]/gi, '')
          .replace(/\s*\[FACTUAL DATA\]\s*/gi, '')
          .replace(/\s*\[CALCULATED METRIC(S)?\]\s*/gi, '')
          .replace(/\s*\[AI INTERPRETATION\]\s*/gi, '')
          // Currency symbol normalization for Helvetica PDF fonts
          .replace(/₹/g, 'Rs. ')
          .replace(/\u20B9/g, 'Rs. ')
          .replace(/INR\s*\([¹₹]\)/gi, 'INR (Rs.)')
          .replace(/\(¹\)/g, '(Rs.)')
          .replace(/¹/g, 'Rs. ')
          // Keep remaining bracket content clean
          .replace(/\[([^\]]+)\]/g, '$1')
          // Strip emojis & unicode symbols
          .replace(/[\u{1F300}-\u{1F9FF}\u{2600}-\u{26FF}\u{2700}-\u{27BF}\u{1F600}-\u{1F64F}\u{1F680}-\u{1F6FF}\u{2300}-\u{23FF}\u{2B50}\u{FE0F}]/gu, '')
          .replace(/[🟢📰🛡️⚖️📈🤖⚠️💡▸•►✓✔✕]/gu, '')
          .replace(/\*\*(.*?)\*\*/g, '$1')
          .replace(/\*(.*?)\*/g, '$1')
          .replace(/_{1,2}(.*?)_{1,2}/g, '$1')
          .replace(/`{1,3}(.*?)`{1,3}/g, '$1')
          .replace(/Rs\.\s*Rs\./g, 'Rs.')
          .replace(/\s+:/g, ':')
          .replace(/[ \t]+/g, ' ')
          .trim();
      };

      const checkPageBreak = (neededHeight) => {
        if (y + neededHeight > pageHeight - margin - 25) {
          doc.addPage();
          y = margin;
          renderHeader();
        }
      };

      const renderHeader = () => {
        doc.setFontSize(7.5);
        doc.setFont('helvetica', 'bold');
        doc.setTextColor(100, 116, 139);
        doc.text(`MULTI-AGENT STOCK RESEARCH ANALYST  |  ${selectedTask?.ticker || 'STOCK'}`, margin, 24);
        doc.setDrawColor(226, 232, 240);
        doc.setLineWidth(0.6);
        doc.line(margin, 30, pageWidth - margin, 30);
      };

      // 1. Institutional Header Banner Box with Emerald Left Accent
      doc.setFillColor(15, 23, 42);
      doc.roundedRect(margin, y, contentWidth, 78, 4, 4, 'F');
      doc.setFillColor(16, 185, 129);
      doc.roundedRect(margin, y, 5, 78, 2, 2, 'F');

      doc.setFontSize(7.5);
      doc.setFont('helvetica', 'bold');
      doc.setTextColor(16, 185, 129);
      doc.text('AI-POWERED MULTI-AGENT EQUITY RESEARCH REPORT', margin + 16, y + 18);

      doc.setFontSize(16.5);
      doc.setFont('helvetica', 'bold');
      doc.setTextColor(255, 255, 255);
      doc.text(`${selectedTask?.ticker || 'EQUITY'} — ${cleanText(selectedTask?.company_name)}`, margin + 16, y + 38);

      doc.setFontSize(8.8);
      doc.setFont('helvetica', 'normal');
      doc.setTextColor(56, 189, 248);
      doc.text(`Exchange: ${selectedTask?.market || 'NSE'}   •   Analysis Horizon: ${selectedTask?.requested_period || '6 Months'}`, margin + 16, y + 53);

      doc.setFontSize(7.8);
      doc.setTextColor(148, 163, 184);
      const genDate = new Date(activeReport?.created_at || selectedTask?.created_at || Date.now()).toLocaleString();
      const supInfo = activeReport?.agent_data?.supervisor;
      const supBadge = supInfo
        ? `   •   LangGraph: ${supInfo.total_duration_sec ?? '-'}s (${supInfo.validation_report?.passed_count ?? 4}/${supInfo.validation_report?.total_agents ?? 4} Validated)`
        : '';
      doc.text(`Generated: ${genDate}   •   Source: yfinance & Permitted RSS${supBadge}`, margin + 16, y + 67);

      y += 90;

      // 2. Table of Contents (matching sequentially re-numbered checklist selections)
      const tocRawSections = (activeReport.report_content || '').split(/(?=### \d+\.)/);
      const tocItems = [];
      let tocIdx = 0;
      tocRawSections.forEach((sec) => {
        const trimmed = sec.trim();
        if (!trimmed) return;
        const headerLine = trimmed.split('\n')[0] || '';
        const secNumMatch = headerLine.match(/###\s+(\d+)\./);
        const secNumber = secNumMatch ? Number(secNumMatch[1]) : null;
        if (!secNumber) return;
        if (secNumber !== 7 && secNumber !== 8 && includeMap[secNumber] === false) return;
        tocIdx += 1;
        const titleOnly = cleanText(headerLine.replace(/^###\s+\d+\.\s*/, ''));
        tocItems.push(`${tocIdx}. ${titleOnly}`);
      });

      if (tocItems.length > 0) {
        const tocHeight = 26 + Math.ceil(tocItems.length / 2) * 12;
        checkPageBreak(tocHeight + 12);
        doc.setFillColor(248, 250, 252);
        doc.setDrawColor(226, 232, 240);
        doc.setLineWidth(0.7);
        doc.roundedRect(margin, y, contentWidth, tocHeight, 3, 3, 'FD');
        doc.setFontSize(8.2);
        doc.setFont('helvetica', 'bold');
        doc.setTextColor(15, 23, 42);
        doc.text('TABLE OF CONTENTS', margin + 10, y + 14);
        doc.setFontSize(7.8);
        doc.setFont('helvetica', 'normal');
        doc.setTextColor(71, 85, 105);
        tocItems.forEach((item, idx) => {
          const colX = idx % 2 === 0 ? margin + 10 : margin + contentWidth / 2 + 4;
          const rowY = y + 27 + Math.floor(idx / 2) * 12;
          doc.text(item, colX, rowY);
        });
        y += tocHeight + 12;
      }

      // 4. Executive Synthesis Callout Box
      const rawSummary = cleanText(
        (activeReport.summary || '')
          .replace(/Currency Notice.*?\./gi, '')
          .replace(/All valuation multiples and metrics for .*? are denominated in .*?\./gi, '')
      );
      doc.setFontSize(8.3);
      doc.setFont('helvetica', 'normal');
      const summaryLines = doc.splitTextToSize(rawSummary, contentWidth - 28);
      const synBoxH = 26 + summaryLines.length * 11.5;
      checkPageBreak(synBoxH + 14);
      doc.setFillColor(240, 253, 244);
      doc.setDrawColor(167, 243, 208);
      doc.setLineWidth(0.7);
      doc.roundedRect(margin, y, contentWidth, synBoxH, 3, 3, 'FD');
      doc.setFillColor(16, 185, 129);
      doc.rect(margin, y, 3.5, synBoxH, 'F');

      doc.setFontSize(9);
      doc.setFont('helvetica', 'bold');
      doc.setTextColor(6, 95, 70);
      doc.text('EXECUTIVE SYNTHESIS', margin + 12, y + 14);

      doc.setFontSize(8.3);
      doc.setFont('helvetica', 'normal');
      doc.setTextColor(30, 41, 59);
      doc.text(summaryLines, margin + 12, y + 27);
      y += synBoxH + 16;

      // Detailed Sections (sequential numbering + async chart embedding)
      const content = activeReport.report_content || '';
      const rawSections = content.split(/(?=### \d+\.)/);
      let displaySecIndex = 0;

      for (const sec of rawSections) {
        const trimmed = sec.trim();
        if (!trimmed) continue;

        const lines = trimmed.split('\n');
        const headerLine = lines[0] || '';
        const bodyLines = lines.slice(1);
        const secNumMatch = headerLine.match(/###\s+(\d+)\./);
        const secNumber = secNumMatch ? Number(secNumMatch[1]) : null;

        // Filter out unchecked optional sections (Sections 7 & 8 are always included)
        if (secNumber && secNumber !== 7 && secNumber !== 8 && includeMap[secNumber] === false) {
          continue;
        }

        const rawHeadingText = cleanText(headerLine.replace(/^###\s+/, ''));
        if (!rawHeadingText) continue;

        let cleanHeading = rawHeadingText;
        if (secNumber) {
          displaySecIndex += 1;
          cleanHeading = `${displaySecIndex}. ${rawHeadingText.replace(/^\d+\.\s*/, '')}`;
        }

        checkPageBreak(45);
        doc.setFillColor(241, 245, 249);
        doc.setDrawColor(226, 232, 240);
        doc.setLineWidth(0.5);
        doc.roundedRect(margin, y, contentWidth, 20, 2.5, 2.5, 'FD');
        doc.setFillColor(15, 23, 42);
        doc.rect(margin, y, 3.5, 20, 'F');
        doc.setFontSize(9.5);
        doc.setFont('helvetica', 'bold');
        doc.setTextColor(15, 23, 42);
        doc.text(cleanHeading, margin + 10, y + 13.5);
        y += 32; // Clear separation between heading box and first bullet point

        bodyLines.forEach((bLine) => {
          const bTrim = bLine.trim();
          if (!bTrim) return;

          // Suppress duplicate currency notices
          if (bTrim.toLowerCase().includes('currency notice')) return;

          let isBullet = bTrim.startsWith('- ') || bTrim.startsWith('* ');
          let cleanedLine = cleanText(bTrim.replace(/^[-*]\s+/, ''));
          if (!cleanedLine) return;

          const textX = isBullet ? margin + bulletIndent : margin + 4;
          const availableWidth = isBullet ? bulletTextWidth : (contentWidth - textPaddingRight);
          const splitLines = doc.splitTextToSize(cleanedLine, availableWidth);

          checkPageBreak(splitLines.length * 12 + 4);

          if (isBullet) {
            // Draw clean, perfectly vertically centered emerald bullet dot
            doc.setFillColor(16, 185, 129);
            doc.circle(margin + 6, y - 2.8, 1.8, 'F');
          }

          // Check if line has a bold key: value label
          const colonIdx = cleanedLine.indexOf(':');
          if (isBullet && colonIdx > 0 && colonIdx < 35) {
            const label = cleanedLine.slice(0, colonIdx + 1);
            const val = cleanedLine.slice(colonIdx + 1).trim();

            doc.setFontSize(8.5);
            doc.setFont('helvetica', 'bold');
            const labelWidth = doc.getTextWidth(label + ' ');

            if (splitLines.length === 1) {
              doc.setTextColor(30, 41, 59);
              doc.text(label, textX, y);
              doc.setFont('helvetica', 'normal');
              const urlMatch = val.match(/(https?:\/\/[^\s\)]+)/);
              if (urlMatch) {
                doc.setTextColor(2, 132, 199);
                doc.text(val, textX + labelWidth, y);
                doc.link(textX + labelWidth, y - 9, Math.min(availableWidth, doc.getTextWidth(val)), 12, { url: urlMatch[1] });
              } else {
                doc.setTextColor(51, 65, 85);
                doc.text(val, textX + labelWidth, y);
              }
              y += 12 + 3.5;
            } else {
              // Multi-line bullet: bold label followed by value wrapped with clean hanging indent
              const firstLineRemainingWidth = availableWidth - labelWidth;
              const valWords = val.split(' ');
              let line1 = '';
              let wIdx = 0;
              doc.setFont('helvetica', 'normal');
              while (wIdx < valWords.length) {
                const test = line1 ? line1 + ' ' + valWords[wIdx] : valWords[wIdx];
                if (doc.getTextWidth(test) <= firstLineRemainingWidth) {
                  line1 = test;
                  wIdx++;
                } else {
                  break;
                }
              }
              const remText = valWords.slice(wIdx).join(' ');
              const remLines = remText ? doc.splitTextToSize(remText, availableWidth) : [];

              checkPageBreak((remLines.length + 1) * 12 + 4);

              // Print Line 1: Bold label + first line of val
              doc.setFont('helvetica', 'bold');
              doc.setTextColor(30, 41, 59);
              doc.text(label, textX, y);

              doc.setFont('helvetica', 'normal');
              doc.setTextColor(51, 65, 85);
              if (line1) {
                doc.text(line1, textX + labelWidth, y);
              }

              // Print Remaining lines: Clean hanging indent under textX
              remLines.forEach((rLine, rIdx) => {
                doc.text(rLine, textX, y + (rIdx + 1) * 12);
              });

              y += (remLines.length + 1) * 12 + 3.5;
            }
          } else {
            // Multi-line non-bullet or unstructured text
            doc.setFontSize(8.5);
            doc.setFont('helvetica', 'normal');
            doc.setTextColor(51, 65, 85);
            doc.text(splitLines, textX, y);
            y += splitLines.length * 12 + 3.5;
          }
        });

        // Capture and embed matching section chart if rendered in DOM and Charts option is checked
        if (includeMap.charts !== false && secNumber && [2, 3, 4, 5].includes(secNumber)) {
          const chartEl = document.querySelector(`[data-report-chart="sec-${secNumber}"]`);
          if (chartEl) {
            try {
              const chartRect = chartEl.getBoundingClientRect();
              const canvas = await html2canvas(chartEl, {
                backgroundColor: '#070b11',
                scale: 2,
                useCORS: true,
                logging: false,
              });
              const imgData = canvas.toDataURL('image/png');
              let imgW = contentWidth;
              let imgH = (canvas.height * imgW) / Math.max(1, canvas.width);
              if (imgH > 280) {
                const ratio = 280 / imgH;
                imgH = 280;
                imgW = imgW * ratio;
              }
              checkPageBreak(imgH + 16);
              const imgStartY = y;
              doc.addImage(imgData, 'PNG', margin, imgStartY, imgW, imgH);
              doc.setDrawColor(203, 213, 225);
              doc.setLineWidth(0.8);
              doc.roundedRect(margin, imgStartY, imgW, imgH, 3, 3, 'S');

              // Overlay clickable PDF link annotations over any <a> tags inside the captured chart/table
              if (chartRect.width > 0 && chartRect.height > 0) {
                const linkEls = chartEl.querySelectorAll('a[href]');
                linkEls.forEach((aEl) => {
                  const href = aEl.getAttribute('href');
                  if (!href) return;
                  const r = aEl.getBoundingClientRect();
                  const relX = (r.left - chartRect.left) / chartRect.width;
                  const relY = (r.top - chartRect.top) / chartRect.height;
                  const relW = r.width / chartRect.width;
                  const relH = r.height / chartRect.height;
                  doc.link(
                    margin + relX * imgW - 4,
                    imgStartY + relY * imgH - 2,
                    Math.max(28, relW * imgW + 8),
                    Math.max(12, relH * imgH + 4),
                    { url: href }
                  );
                });
              }

              y += imgH + 12;
            } catch {
              // Skip chart image if html2canvas fails on an element
            }
          }
        }

        y += 14; // Clean separation between sections
      }

      // Limitations & Disclaimer Callout Box
      if (activeReport.limitations) {
        const limClean = cleanText(activeReport.limitations);
        doc.setFontSize(8);
        doc.setFont('helvetica', 'normal');
        const limLines = doc.splitTextToSize(limClean, contentWidth - 28);
        const limBoxH = 26 + limLines.length * 11;
        checkPageBreak(limBoxH + 14);
        doc.setFillColor(255, 251, 235);
        doc.setDrawColor(252, 211, 77);
        doc.setLineWidth(0.7);
        doc.roundedRect(margin, y, contentWidth, limBoxH, 3, 3, 'FD');
        doc.setFillColor(245, 158, 11);
        doc.rect(margin, y, 3.5, limBoxH, 'F');

        doc.setFontSize(8.5);
        doc.setFont('helvetica', 'bold');
        doc.setTextColor(180, 83, 9);
        doc.text('DISCLAIMER & LIMITATIONS', margin + 12, y + 14);

        doc.setFontSize(8);
        doc.setFont('helvetica', 'normal');
        doc.setTextColor(120, 53, 15);
        doc.text(limLines, margin + 12, y + 26);
        y += limBoxH + 14;
      }

      // Page Numbers and Footer Rule
      const totalPages = doc.internal.getNumberOfPages();
      for (let i = 1; i <= totalPages; i++) {
        doc.setPage(i);
        doc.setDrawColor(226, 232, 240);
        doc.setLineWidth(0.6);
        doc.line(margin, pageHeight - 28, pageWidth - margin, pageHeight - 28);
        doc.setFontSize(7.5);
        doc.setFont('helvetica', 'normal');
        doc.setTextColor(100, 116, 139);
        doc.text(`Page ${i} of ${totalPages}`, pageWidth - margin - 45, pageHeight - 15);
        doc.text('AI-Powered Multi-Agent Research Analyst  •  For Research Purposes Only', margin, pageHeight - 15);
      }

      doc.save(`${selectedTask?.ticker || 'Stock'}_Research_Report.pdf`);
    } catch (err) {
      console.error('Failed to generate PDF:', err);
      window.print();
    }
  };

  const handleDownloadExcel = async () => {
    if (!selectedTask?.task_id) return;
    try {
      const blobData = await dashboardService.downloadResearchExcel(selectedTask.task_id);
      const blob = new Blob([blobData], {
        type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
      });
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.setAttribute('download', `${selectedTask?.ticker || 'Stock'}_Research_Report.xlsx`);
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      URL.revokeObjectURL(url);
    } catch (err) {
      console.error('Failed to download Excel report:', err);
    }
  };

  const handleDownloadMarkdown = (sectionFilter = null) => {
    if (!activeReport) return;
    const includeMap = sectionFilter
      ? { ...sectionFilter, 7: true, 8: true }
      : { 1: true, 2: true, 3: true, 4: true, 5: true, 6: true, charts: true, 7: true, 8: true };
    const reportDate = new Date(activeReport?.created_at || selectedTask?.created_at).toLocaleDateString('en-US', {
      year: 'numeric',
      month: 'long',
      day: 'numeric'
    });

    // Filter & sequentially re-number markdown sections based on checklist (always keep Sections 7 & 8)
    let mdDisplayIndex = 0;
    const filteredContent = (activeReport.report_content || '')
      .split(/(?=### \d+\.)/)
      .filter((sec) => {
        const trimmed = sec.trim();
        if (!trimmed) return false;
        const m = trimmed.match(/^###\s+(\d+)\./);
        if (!m) return true;
        const n = Number(m[1]);
        if (n === 7 || n === 8) return true;
        return includeMap[n] !== false;
      })
      .map((sec) => {
        const trimmed = sec.trim();
        const m = trimmed.match(/^###\s+\d+\.\s*(.*)/);
        if (!m) return trimmed;
        mdDisplayIndex += 1;
        return trimmed.replace(/^###\s+\d+\.\s*/, `### ${mdDisplayIndex}. `);
      })
      .join('\n\n');

    // Build Mermaid visual charts from agent_data for Markdown viewers (if Charts checked)
    const ad = activeReport.agent_data || {};
    let chartsMd = '';

    if (includeMap.charts !== false) {
      const fundBars = ad.fundamental?.revenue_earnings?.multi_year_chart;
      if (includeMap[2] !== false && fundBars?.length) {
        const years = fundBars.map((b) => `"${b.year}"`).join(', ');
        const revs = fundBars.map((b) => Math.round((Number(b.revenue) || 0) / 1e7)).join(', ');
        const nis = fundBars.map((b) => Math.round((Number(b.net_income) || 0) / 1e7)).join(', ');
        chartsMd += `\n### Fundamental Chart: Revenue vs Net Income\n\`\`\`mermaid\nxychart-beta\n    title "Revenue & Net Income Trajectory"\n    x-axis [${years}]\n    bar [${revs}]\n    line [${nis}]\n\`\`\`\n`;
      }

      const techFc = ad.technical?.ml_forecast;
      if (includeMap[3] !== false && techFc?.past_series?.length && techFc?.future_series?.length) {
        const pSlice = techFc.past_series.slice(-6);
        const fSlice = techFc.future_series.slice(0, 6);
        const labels = [...pSlice.map((p) => `"${p.date.slice(5)}"`), ...fSlice.map((f) => `"${f.date.slice(5)}"`)].join(', ');
        const vals = [...pSlice.map((p) => Number(p.close).toFixed(1)), ...fSlice.map((f) => Number(f.predicted_close).toFixed(1))].join(', ');
        chartsMd += `\n### Technical Chart: Past vs ML Future (${techFc.horizon_label})\n\`\`\`mermaid\nxychart-beta\n    title "Technical Price & ML Forecast"\n    x-axis [${labels}]\n    line [${vals}]\n\`\`\`\n`;
      }

      const sb = ad.news?.sentiment_breakdown;
      if (includeMap[4] !== false && sb) {
        chartsMd += `\n### News Sentiment Distribution\n\`\`\`mermaid\npie title News Sentiment Breakdown\n    "Positive" : ${sb.positive || 0}\n    "Neutral" : ${sb.neutral || 0}\n    "Negative" : ${sb.negative || 0}\n\`\`\`\n`;
      }

      const ddRisk = ad.risk?.drawdown_and_profit;
      const riskScen = ad.risk?.alternative_scenarios;
      if (includeMap[5] !== false && ddRisk && riskScen?.summary) {
        const sSum = riskScen.summary;
        chartsMd += `\n### Risk Chart: Alternative Scenarios (${riskScen.horizon_label})\n\`\`\`mermaid\nxychart-beta\n    title "Alternative Scenarios (% Change)"\n    x-axis ["High", "Mixed", "Low", "Max Profit", "Max Drawdown"]\n    bar [${sSum.high?.change_pct ?? 0}, ${sSum.mixed?.change_pct ?? 0}, ${sSum.low?.change_pct ?? 0}, ${ddRisk.max_profit_pct ?? 0}, ${ddRisk.max_drawdown_pct ?? 0}]\n\`\`\`\n`;
      }
    }

    const mdTocLines = filteredContent
      .split('\n')
      .filter((line) => line.startsWith('### '))
      .map((line) => `- ${line.replace(/^###\s+/, '').trim()}`)
      .join('\n');
    const supMd = ad.supervisor
      ? `LangGraph Supervisor: ${ad.supervisor.total_duration_sec ?? '-'}s (${ad.supervisor.validation_report?.passed_count ?? 4}/${ad.supervisor.validation_report?.total_agents ?? 4} Validated)\n`
      : '';

    const mdText = `# Research Report: ${selectedTask?.ticker} - ${selectedTask?.company_name}
Report Generated Date: ${reportDate}
Data Source: yfinance API
Data Retrieval Timestamp: ${new Date(selectedTask?.created_at).toLocaleString()}
Market Exchange: ${selectedTask?.market} | Horizon: ${selectedTask?.requested_period}
${supMd}
> **Classification Key:** \`[Factual Data]\` = Official/API values | \`[Calculated Metric]\` = Formula-derived | \`[AI Interpretation]\` = Model/NLG analysis

${mdTocLines ? `## Table of Contents\n${mdTocLines}\n` : ''}
## Executive Summary
${activeReport.summary}

## Detailed Findings
${filteredContent}
${chartsMd ? `\n## Agent Charts & Visual Data\n${chartsMd}` : ''}
## Limitations & Disclaimer
${activeReport.limitations}
`;
    const blob = new Blob([mdText], { type: 'text/markdown;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.setAttribute('download', `${selectedTask?.ticker || 'Stock'}_Research_Report.md`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  // Market Analytics Hub State (Appears only when user searches or selects a stock)
  const [analyticsTicker, setAnalyticsTicker] = useState(null);

  const handleSelectStockForAnalytics = (selectedTicker) => {
    setAnalyticsTicker(selectedTicker);
    // Smooth scroll down to the analytics hub
    setTimeout(() => {
      const el = document.getElementById('analytics-hub');
      if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }, 100);
  };

  const handleQuickAddWatchlist = async (tickerToAdd) => {
    try {
      await dashboardService.addToWatchlist(tickerToAdd, activeWatchlistId);
      fetchWatchlist(activeWatchlistId);
    } catch (e) {
      console.error('Failed to add to watchlist:', e);
    }
  };

  // USD currency confirmation modal (for watchlist, preference, analytics)
  const [usdConfirm, setUsdConfirm] = useState({ open: false, stock: null, type: null, targetMarket: null });

  // Form state for new research
  const [researchForm, setResearchForm] = useState({
    ticker: '',
    company_name: '',
    market: 'NSE',
    requested_period: '6 Months',
  });

  const fetchWatchlists = useCallback(async () => {
    try {
      const lists = await dashboardService.getWatchlists();
      setWatchlists(lists || []);
      if (lists && lists.length > 0 && !activeWatchlistId) {
        setActiveWatchlistId(lists[0].watchlist_id);
        return lists[0].watchlist_id;
      }
      return activeWatchlistId;
    } catch (err) {
      console.error('Error fetching watchlists:', err);
      return null;
    }
  }, [activeWatchlistId]);

  const fetchWatchlist = useCallback(async (targetWlId = null) => {
    try {
      setLoadingWatchlist(true);
      const wlId = targetWlId || activeWatchlistId;
      const data = await dashboardService.getWatchlist(wlId);
      setWatchlist(data || []);
    } catch (err) {
      console.error('Error fetching watchlist:', err);
    } finally {
      setLoadingWatchlist(false);
    }
  }, [activeWatchlistId]);

  const handleCreateWatchlist = async (e) => {
    e.preventDefault();
    const cleaned = newWatchlistName.trim();
    if (!cleaned) return;
    try {
      const created = await dashboardService.createWatchlist(cleaned);
      setNewWatchlistName('');
      setShowNewWatchlistInput(false);
      await fetchWatchlists();
      setActiveWatchlistId(created.watchlist_id);
      fetchWatchlist(created.watchlist_id);
    } catch (err) {
      alert(err?.response?.data?.detail || 'Could not create watchlist');
    }
  };

  const handleDeleteWatchlist = async (wlId) => {
    try {
      await dashboardService.deleteWatchlist(wlId);
      const lists = await dashboardService.getWatchlists();
      setWatchlists(lists || []);
      const nextId = lists?.[0]?.watchlist_id || null;
      setActiveWatchlistId(nextId);
      fetchWatchlist(nextId);
    } catch (err) {
      alert(err?.response?.data?.detail || 'Could not delete watchlist');
    }
  };

  const fetchRecentResearch = useCallback(async () => {
    try {
      setLoadingResearch(true);
      const data = await dashboardService.getRecentResearch();
      setRecentResearch(data || []);
    } catch (err) {
      console.error('Error fetching recent research:', err);
    } finally {
      setLoadingResearch(false);
    }
  }, []);

  const fetchPreferences = useCallback(async () => {
    try {
      const data = await dashboardService.getPreferences();
      if (data) {
        setPreferences({
          preferred_market: data.preferred_market || 'NSE',
          preferred_period: data.preferred_period || '6 Months',
        });
      }
    } catch (err) {
      console.error('Failed to load user preferences:', err);
    }
  }, []);

  useEffect(() => {
    fetchWatchlists().then((firstId) => {
      if (firstId) fetchWatchlist(firstId);
      else fetchWatchlist();
    });
    fetchRecentResearch();
    fetchPreferences();
  }, [fetchRecentResearch, fetchPreferences]);

  const handleSavePreferences = async (e) => {
    if (e) e.preventDefault();
    try {
      setSavingPreferences(true);
      await dashboardService.updatePreferences(preferences);
      setPrefSavedMessage('Preferences saved to database!');
      setTimeout(() => setPrefSavedMessage(''), 2500);
    } catch (err) {
      console.error('Failed to save preferences:', err);
    } finally {
      setSavingPreferences(false);
    }
  };

  const handleRemoveFromWatchlist = async (savedStockId) => {
    try {
      await dashboardService.removeFromWatchlist(savedStockId);
      setWatchlist((prev) => prev.filter((item) => item.saved_stock_id !== savedStockId));
    } catch (err) {
      console.error('Failed to remove stock:', err);
    }
  };

  const openResearchModal = (ticker, companyName = '', market = '') => {
    let detectedMarket = preferences.preferred_market;
    if (market) {
      if (market.includes('NSE') || market.includes('India')) detectedMarket = 'NSE';
      else if (market.includes('BSE')) detectedMarket = 'BSE';
      else if (market.includes('NASDAQ')) detectedMarket = 'NASDAQ';
      else if (market.includes('NYSE') || market.includes('United States')) detectedMarket = 'NYSE';
    }

    setResearchForm({
      ticker: ticker,
      company_name: companyName,
      market: detectedMarket,
      requested_period: preferences.preferred_period || '6 Months',
    });
    setIsResearchModalOpen(true);
  };

  const handleLaunchResearch = async (e) => {
    e.preventDefault();
    if (!researchForm.ticker) return;

    setIsResearchModalOpen(false);
    setIsOrchestrationOpen(true);
    setOrchPhase('running');
    setOrchElapsed(0);
    setOrchStepIdx(0);
    setOrchTask(null);
    setOrchReport(null);
    setOrchError(null);

    const startedAt = Date.now();
    const timer = setInterval(() => {
      const sec = (Date.now() - startedAt) / 1000;
      setOrchElapsed(sec);
      setOrchStepIdx(Math.min(5, Math.floor(sec / 2.2)));
    }, 100);

    try {
      setLaunchingResearch(true);
      const createdTask = await dashboardService.createResearchTask(researchForm);
      setOrchTask(createdTask);
      const [reportData] = await Promise.all([
        dashboardService.getResearchReport(createdTask.task_id),
        fetchRecentResearch(),
      ]);
      setOrchReport(reportData);
      setOrchStepIdx(6);
      setOrchPhase('completed');
    } catch (err) {
      console.error('Failed to launch research:', err);
      setOrchError(err?.response?.data?.detail || 'Orchestration failed. Please retry.');
      setOrchPhase('error');
    } finally {
      clearInterval(timer);
      setLaunchingResearch(false);
    }
  };

  const handleOpenReport = async (task) => {
    try {
      setSelectedTask(task);
      setPreviousReport(null);
      setLoadingReport(true);
      setIsReportModalOpen(true);
      const reportData = await dashboardService.getResearchReport(task.task_id);
      setActiveReport(reportData);

      // Find the most recent earlier completed report for the same stock (UI-only diff)
      const prevTask = (recentResearch || [])
        .filter(
          (t) =>
            t.ticker === task.ticker &&
            t.task_id !== task.task_id &&
            t.has_report &&
            new Date(t.created_at) < new Date(task.created_at)
        )
        .sort((a, b) => new Date(b.created_at) - new Date(a.created_at))[0];

      if (prevTask) {
        try {
          const prevData = await dashboardService.getResearchReport(prevTask.task_id);
          setPreviousReport({ ...prevData, created_at: prevTask.created_at });
        } catch {
          setPreviousReport(null);
        }
      }
    } catch (err) {
      console.error('Failed to load report:', err);
    } finally {
      setLoadingReport(false);
    }
  };

  const handleDeleteResearch = async (taskId) => {
    if (!window.confirm('Are you sure you want to delete this research report?')) {
      return;
    }
    try {
      await dashboardService.deleteResearch(taskId);
      setRecentResearch((prev) => prev.filter((t) => t.task_id !== taskId));
      if (selectedTask?.task_id === taskId) {
        setIsReportModalOpen(false);
        setActiveReport(null);
        setSelectedTask(null);
      }
    } catch (err) {
      console.error('Failed to delete research report:', err);
    }
  };

  const isUSMarket = (market) => market === 'NASDAQ' || market === 'NYSE';

  const displayName = user?.full_name || 'Stock Researcher';

  return (
    <div className="min-h-screen w-full overflow-x-clip bg-[#05080a] text-slate-100 flex flex-col justify-between selection:bg-emerald-500 selection:text-white">
      {/* Top Navigation */}
      <Navbar />

      {/* Main Container */}
      <main className="flex-1 w-full px-4 sm:px-6 lg:px-10 py-6 space-y-7">

        {/* Welcome Section */}
        <section className="relative flex items-center min-h-[135px] sm:min-h-[155px] px-3 sm:px-6 py-4 overflow-hidden rounded-2xl">
          {/* Left Text */}
          <div className="relative z-10 max-w-xl">
            <h1 className="text-2xl sm:text-3xl lg:text-4xl font-extrabold text-white tracking-tight leading-tight drop-shadow-md">
              Welcome back, <span className="text-white">{displayName}</span>!
            </h1>
            <p className="mt-1.5 text-sm sm:text-base text-slate-300/90 font-normal drop-shadow-sm">
              Your stock research workspace.
            </p>
          </div>

          {/* Globe & Candlesticks graphic */}
          <div className="absolute inset-0 w-full h-full pointer-events-none select-none overflow-hidden flex justify-end items-center">
            <div className="relative w-full h-full flex justify-end">
              <img
                src="/images/dashboard-globe.png"
                alt="Digital Financial Globe and Market Growth"
                className="w-full sm:w-[92%] lg:w-[85%] h-full object-cover object-right opacity-85 sm:opacity-90"
              />
              <div className="absolute inset-0 bg-gradient-to-r from-[#05080a] via-[#05080a]/60 to-transparent pointer-events-none" />
            </div>
          </div>
        </section>

        {/* Section: User Preferences Control Bar */}
        <section className="bg-[#0b0f15] border border-[#1c2533] rounded-2xl p-4 sm:p-5 shadow-sm">
          <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-4">

            <div className="flex items-center gap-3">
              <div className="w-9 h-9 rounded-lg bg-emerald-500/10 border border-emerald-500/30 flex items-center justify-center text-emerald-400 shrink-0">
                <SlidersHorizontal className="w-4 h-4" />
              </div>
              <div>
                <h3 className="text-sm font-bold text-white">Research Preferences</h3>
                <p className="text-xs text-slate-400">Save default market exchange and historical analysis horizon</p>
              </div>
            </div>

            <div className="flex items-center flex-wrap gap-3 w-full md:w-auto">
              {/* Market Preference Dropdown */}
              <div className="flex items-center gap-1.5">
                <span className="text-xs text-slate-400 font-medium">Market:</span>
                <select
                  value={preferences.preferred_market}
                  onChange={(e) => {
                    const newMarket = e.target.value;
                    if (newMarket === 'NASDAQ' || newMarket === 'NYSE') {
                      setUsdConfirm({
                        open: true,
                        type: 'preference',
                        targetMarket: newMarket,
                        stock: null,
                      });
                    } else {
                      setPreferences({ ...preferences, preferred_market: newMarket });
                    }
                  }}
                  className="px-3 py-1.5 bg-[#111620] border border-[#1e293b] rounded-lg text-xs font-semibold text-white focus:outline-none focus:border-emerald-500 transition-colors"
                >
                  <option value="NSE">NSE (India)</option>
                  <option value="BSE">BSE (India)</option>
                  <option value="NASDAQ">NASDAQ (US)</option>
                  <option value="NYSE">NYSE (US)</option>
                </select>
              </div>

              {/* Analysis Period Dropdown */}
              <div className="flex items-center gap-1.5">
                <span className="text-xs text-slate-400 font-medium">Period:</span>
                <select
                  value={preferences.preferred_period}
                  onChange={(e) => setPreferences({ ...preferences, preferred_period: e.target.value })}
                  className="px-3 py-1.5 bg-[#111620] border border-[#1e293b] rounded-lg text-xs font-semibold text-white focus:outline-none focus:border-emerald-500 transition-colors"
                >
                  <option value="1 Month">1 Month</option>
                  <option value="3 Months">3 Months</option>
                  <option value="6 Months">6 Months</option>
                  <option value="1 Year">1 Year</option>
                  <option value="5 Years">5 Years</option>
                </select>
              </div>

              {/* Save Preferences Button */}
              <button
                type="button"
                onClick={handleSavePreferences}
                disabled={savingPreferences}
                className="flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold shadow-sm transition-all disabled:opacity-60 shrink-0"
              >
                {savingPreferences ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <Check className="w-3.5 h-3.5" />
                )}
                <span>Save</span>
              </button>

              {prefSavedMessage && (
                <span className="text-xs text-emerald-400 font-medium animate-fade-in">
                  ✓ {prefSavedMessage}
                </span>
              )}
            </div>

          </div>
        </section>

        {/* Stock Search Section */}
        <section>
          <StockSearch
            watchlists={watchlists}
            onWatchlistUpdated={(wlId) => {
              fetchWatchlists();
              fetchWatchlist(wlId || activeWatchlistId);
            }}
            onStartResearch={openResearchModal}
            onSelectStock={handleSelectStockForAnalytics}
          />
        </section>

        {/* Module 2: Market Analytics & Financial Intelligence Hub */}
        {analyticsTicker && (
          <section id="analytics-hub" className="animate-fade-in">
            <StockAnalyticsHub
              ticker={analyticsTicker}
              initialPeriod={preferences.preferred_period}
              onClose={() => setAnalyticsTicker(null)}
              onAddToWatchlist={handleQuickAddWatchlist}
              onOpenResearch={openResearchModal}
              onOpenFundamental={(t) => {
                setFundamentalTicker(t);
                setIsFundamentalModalOpen(true);
              }}
              onOpenTechnical={(t) => {
                setTechnicalTicker(t);
                setIsTechnicalModalOpen(true);
              }}
              onOpenNews={(t) => {
                setNewsTicker(t);
                setIsNewsModalOpen(true);
              }}
              onOpenRisk={(t) => {
                setRiskTicker(t);
                setIsRiskModalOpen(true);
              }}
            />
          </section>
        )}

        {/* Research Agents Section */}
        <section className="space-y-4">
          <div className="flex items-center gap-2">
            <LayoutGrid className="w-5 h-5 text-white" />
            <h2 className="text-xl font-bold text-white tracking-tight">Research Agents</h2>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <AgentCard
              title="Fundamental Analysis Agent"
              description="Analyzes company revenue, earnings, profitability, debt, financial ratios, peer benchmarks, and data audits."
              iconType="fundamental"
              status="active"
              onClick={() => {
                const defaultTicker = analyticsTicker || (preferences.preferred_market === 'NASDAQ' || preferences.preferred_market === 'NYSE' ? 'AAPL' : 'INFY.NS');
                setFundamentalTicker(defaultTicker);
                setIsFundamentalModalOpen(true);
              }}
            />
            <AgentCard
              title="Technical Analysis Agent"
              description="Examines historical stock prices, market trends, SMA, EMA, RSI, MACD, volatility, and technical conditions."
              iconType="technical"
              status="active"
              onClick={() => {
                const defaultTicker = analyticsTicker || (preferences.preferred_market === 'NASDAQ' || preferences.preferred_market === 'NYSE' ? 'AAPL' : 'INFY.NS');
                setTechnicalTicker(defaultTicker);
                setIsTechnicalModalOpen(true);
              }}
            />
            <AgentCard
              title="News and Sentiment Analysis Agent"
              description="Analyzes financial news, official announcements, corporate events, sentiment, and conflicting reports."
              iconType="news"
              status="active"
              onClick={() => {
                const defaultTicker = analyticsTicker || (preferences.preferred_market === 'NASDAQ' || preferences.preferred_market === 'NYSE' ? 'AAPL' : 'INFY.NS');
                setNewsTicker(defaultTicker);
                setIsNewsModalOpen(true);
              }}
            />
            <AgentCard
              title="Risk Analysis Agent"
              description="Evaluates historical volatility, maximum drawdown, financial/sector risks, cross-agent conflicts, and alternative scenarios."
              iconType="risk"
              status="active"
              onClick={() => {
                const defaultTicker = analyticsTicker || (preferences.preferred_market === 'NASDAQ' || preferences.preferred_market === 'NYSE' ? 'AAPL' : 'INFY.NS');
                setRiskTicker(defaultTicker);
                setIsRiskModalOpen(true);
              }}
            />
          </div>
        </section>

        {/* Bottom Dual Panels: My Watchlist & Recent Research */}
        <section className="grid grid-cols-1 lg:grid-cols-2 gap-6">

          {/* Left Panel: Multi-Watchlist with Tabs */}
          <div className="space-y-3">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <div className="flex items-center gap-2">
                <Star className="w-5 h-5 text-amber-400 fill-amber-400" />
                <h2 className="text-lg font-bold text-white tracking-tight">My Watchlists</h2>
              </div>
              <button
                type="button"
                onClick={() => setShowNewWatchlistInput((v) => !v)}
                className="px-2.5 py-1 rounded-lg text-xs font-semibold bg-[#121924] hover:bg-[#1a2332] text-cyan-300 border border-[#232f42] transition-all"
              >
                + New Watchlist
              </button>
            </div>

            {showNewWatchlistInput && (
              <form onSubmit={handleCreateWatchlist} className="flex items-center gap-2">
                <input
                  type="text"
                  value={newWatchlistName}
                  onChange={(e) => setNewWatchlistName(e.target.value)}
                  placeholder="Watchlist name (e.g. High Volatility, Tech)"
                  className="flex-1 px-3 py-1.5 text-xs rounded-xl bg-[#0b0f15] border border-[#232f42] text-white placeholder-slate-500 focus:outline-none focus:border-cyan-500/60"
                />
                <button
                  type="submit"
                  className="px-3 py-1.5 rounded-xl text-xs font-semibold bg-cyan-500/20 text-cyan-300 border border-cyan-500/40"
                >
                  Create
                </button>
              </form>
            )}

            {/* Watchlist Tabs */}
            {watchlists.length > 0 && (
              <div className="flex items-center gap-1.5 overflow-x-auto pb-1">
                {watchlists.map((wl) => {
                  const isActive = wl.watchlist_id === activeWatchlistId;
                  return (
                    <div
                      key={wl.watchlist_id}
                      className={`flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold border cursor-pointer shrink-0 transition-all ${
                        isActive
                          ? 'bg-amber-500/15 text-amber-300 border-amber-500/40'
                          : 'bg-[#0b0f15] text-slate-400 border-[#1c2533] hover:text-white'
                      }`}
                      onClick={() => {
                        setActiveWatchlistId(wl.watchlist_id);
                        fetchWatchlist(wl.watchlist_id);
                      }}
                    >
                      <span>{wl.name}</span>
                      {watchlists.length > 1 && (
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            handleDeleteWatchlist(wl.watchlist_id);
                          }}
                          className="text-slate-500 hover:text-red-400 ml-1"
                          title="Delete Watchlist"
                        >
                          ×
                        </button>
                      )}
                    </div>
                  );
                })}
              </div>
            )}

            <div className="bg-[#0b0f15] border border-[#1c2533] rounded-2xl p-5 min-h-[220px] flex flex-col justify-center shadow-sm">
              {watchlist.length === 0 ? (
                <div className="flex flex-col items-center justify-center text-center text-slate-400 py-6">
                  <div className="w-12 h-12 rounded-xl bg-[#121924] border border-[#1c2533] flex items-center justify-center mb-3 text-slate-400">
                    <FolderPlus className="w-6 h-6 stroke-[1.5]" />
                  </div>
                  <p className="text-sm font-medium text-slate-400">
                    Your manually saved stocks will appear here.
                  </p>
                </div>
              ) : (
                <div className="divide-y divide-[#18212e] w-full">
                  {watchlist.map((stock) => (
                    <div key={stock.saved_stock_id} className="flex items-center justify-between py-3 px-1 gap-2">
                      {/* Left: ticker + enriched market info (Clickable to open Market Analytics & Financial Intelligence) */}
                      <div
                        onClick={() => {
                          if (stock.is_us_market) {
                            setUsdConfirm({ open: true, stock, type: 'analytics' });
                          } else {
                            handleSelectStockForAnalytics(stock.ticker);
                          }
                        }}
                        className="flex flex-col min-w-0 cursor-pointer group"
                        title="Click to view Market Analytics & Financial Intelligence"
                      >
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="font-bold text-white text-sm tracking-wide group-hover:text-emerald-400 transition-colors">
                            {stock.ticker}
                          </span>
                          {/* Currency badge */}
                          {stock.is_us_market ? (
                            <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded-full bg-amber-950/60 text-amber-400 border border-amber-500/40">$ USD</span>
                          ) : (
                            <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded-full bg-emerald-950/60 text-emerald-400 border border-emerald-500/30">₹ INR</span>
                          )}
                          {stock.exchange && (
                            <span className="text-[10px] text-slate-500 font-medium">{stock.exchange}</span>
                          )}
                        </div>
                        {stock.company_name && (
                          <span className="text-[11px] text-slate-400 truncate max-w-[180px] mt-0.5 group-hover:text-slate-200 transition-colors">
                            {stock.company_name}
                          </span>
                        )}
                        <div className="flex items-center gap-2 mt-0.5">
                          {stock.current_price != null && (
                            <span className="text-xs font-semibold text-slate-200">
                              {stock.currency_symbol || (stock.is_us_market ? '$' : '₹')}{Number(stock.current_price).toFixed(2)}
                            </span>
                          )}
                          {stock.change_percent != null && (
                            <span className={`text-[10px] font-semibold ${stock.change_percent >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                              {stock.change_percent >= 0 ? '+' : ''}{Number(stock.change_percent).toFixed(2)}%
                            </span>
                          )}
                        </div>
                      </div>

                      <div className="flex items-center gap-2 shrink-0">
                        {/* Analyze — USD confirmation for US stocks */}
                        <button
                          onClick={() => {
                            if (stock.is_us_market) {
                              setUsdConfirm({ open: true, stock, type: 'research' });
                            } else {
                              openResearchModal(stock.ticker, stock.company_name, stock.exchange || '');
                            }
                          }}
                          className="flex items-center gap-1 px-2.5 py-1 rounded-md text-xs font-medium bg-emerald-950/40 hover:bg-emerald-900/50 text-emerald-300 border border-emerald-500/30 transition-all"
                          title="Start research for this saved stock"
                        >
                          <Sparkles className="w-3 h-3 text-emerald-400" />
                          <span>Analyze</span>
                        </button>

                        {/* Remove */}
                        <button
                          onClick={() => handleRemoveFromWatchlist(stock.saved_stock_id)}
                          className="p-1.5 rounded-lg text-slate-400 hover:text-red-400 hover:bg-red-950/30 transition-colors"
                          title="Remove from watchlist"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* Right Panel: Recent Research */}
          <div className="space-y-3">
            <div className="flex items-center gap-2">
              <Clock className="w-5 h-5 text-slate-200" />
              <h2 className="text-lg font-bold text-white tracking-tight">Recent Research</h2>
            </div>

            <div className="bg-[#0b0f15] border border-[#1c2533] rounded-2xl p-5 min-h-[220px] flex flex-col justify-center shadow-sm">
              {recentResearch.length === 0 ? (
                <div className="flex flex-col items-center justify-center text-center text-slate-400 py-6">
                  <div className="w-12 h-12 rounded-xl bg-[#121924] border border-[#1c2533] flex items-center justify-center mb-3 text-slate-400">
                    <FileText className="w-6 h-6 stroke-[1.5]" />
                  </div>
                  <p className="text-sm font-medium text-slate-400">
                    Your previous research records will appear here.
                  </p>
                </div>
              ) : (
                <div className="divide-y divide-[#18212e] w-full">
                  {recentResearch.map((task) => (
                    <div key={task.task_id} className="flex items-center justify-between py-3 px-1 gap-2">
                      <div className="min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="font-bold text-white text-sm">{task.ticker}</span>
                          <span className="text-xs text-slate-400 truncate">
                            {task.company_name}
                          </span>
                        </div>
                        <div className="flex items-center gap-2 text-[11px] text-slate-400 mt-0.5">
                          <span className="font-medium text-slate-300">{task.market}</span>
                          <span>•</span>
                          <span>{task.requested_period}</span>
                          <span>•</span>
                          <span>{new Date(task.created_at).toLocaleDateString()}</span>
                        </div>
                      </div>

                      <div className="flex items-center gap-2.5 shrink-0">
                        {/* Research Status Badge */}
                        <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-emerald-950/70 text-emerald-400 border border-emerald-500/40 flex items-center gap-1">
                          <CheckCircle2 className="w-3 h-3 text-emerald-400" />
                          <span>{task.status}</span>
                        </span>

                        {/* Open report */}
                        <button
                          onClick={() => handleOpenReport(task)}
                          className="flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-medium bg-[#141d2a] hover:bg-[#1a2536] text-slate-200 border border-[#243347] transition-all"
                        >
                          <FileText className="w-3 h-3 text-emerald-400" />
                          <span>Report</span>
                        </button>

                        {/* Delete research report individually */}
                        <button
                          onClick={() => handleDeleteResearch(task.task_id)}
                          className="p-1.5 rounded-lg text-slate-400 hover:text-red-400 hover:bg-red-950/30 transition-colors"
                          title="Delete research report"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

        </section>

      </main>

      {/* ── MODAL 1: USD Currency Confirmation (Preference, Watchlist, Analytics) ── */}
      {usdConfirm.open && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/85">
          <div className="w-full max-w-sm bg-[#0b0f15] border border-amber-500/40 rounded-2xl p-6 shadow-2xl">
            <div className="flex items-start gap-3 mb-4">
              <div className="w-10 h-10 rounded-xl bg-amber-500/10 border border-amber-500/30 flex items-center justify-center shrink-0 mt-0.5">
                <AlertTriangle className="w-5 h-5 text-amber-400" />
              </div>
              <div>
                <h3 className="text-base font-bold text-white mb-1">Currency Notice — US Dollar Market</h3>
                {usdConfirm.type === 'preference' ? (
                  <p className="text-sm text-slate-300 leading-relaxed">
                    You have selected <span className="font-semibold text-amber-300">{usdConfirm.targetMarket} (US Market)</span> as your market preference. All stock valuations, historical prices, and analytics will be quoted in <span className="font-bold text-white">US Dollars (USD $)</span>.
                  </p>
                ) : (
                  <p className="text-sm text-slate-300 leading-relaxed">
                    <span className="font-semibold text-amber-300">{usdConfirm.stock?.ticker}</span> is listed on a{' '}
                    <span className="font-semibold text-amber-300">US Exchange ({usdConfirm.stock?.exchange || 'NASDAQ/NYSE'})</span>.
                    All prices and financial data are quoted in{' '}
                    <span className="font-bold text-white">US Dollars (USD $)</span>.
                  </p>
                )}
              </div>
            </div>
            <div className="p-3 rounded-xl bg-amber-950/30 border border-amber-500/20 text-xs text-amber-300/90 mb-5">
              💡 If you are based in India, note that returns and metrics will be affected by USD/INR foreign exchange fluctuations.
            </div>
            <div className="flex items-center gap-3 justify-end">
              <button
                type="button"
                onClick={() => setUsdConfirm({ open: false, stock: null, type: null, targetMarket: null })}
                className="px-4 py-2 rounded-lg border border-[#1e293b] text-xs font-medium text-slate-300 hover:text-white hover:bg-slate-800 transition-colors"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => {
                  if (usdConfirm.type === 'preference') {
                    setPreferences((prev) => ({ ...prev, preferred_market: usdConfirm.targetMarket }));
                    setUsdConfirm({ open: false, stock: null, type: null, targetMarket: null });
                  } else if (usdConfirm.type === 'analytics') {
                    const t = usdConfirm.stock?.ticker;
                    setUsdConfirm({ open: false, stock: null, type: null, targetMarket: null });
                    if (t) handleSelectStockForAnalytics(t);
                  } else {
                    const s = usdConfirm.stock;
                    setUsdConfirm({ open: false, stock: null, type: null, targetMarket: null });
                    if (s) openResearchModal(s.ticker, s.company_name, s.exchange || 'NASDAQ');
                  }
                }}
                className="px-4 py-2 rounded-lg bg-amber-600 hover:bg-amber-500 text-white text-xs font-semibold transition-all shadow-md"
              >
                Yes, Proceed in USD ($)
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ── MODAL 2: Launch Stock Research Task ── */}
      {isResearchModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/85">
          <div className="w-full max-w-md bg-[#0b0f15] border border-[#1c2533] rounded-3xl p-6 sm:p-7 shadow-2xl relative">

            <div className="flex items-center justify-between mb-5">
              <div className="flex items-center gap-2.5">
                <div className="w-8 h-8 rounded-lg bg-emerald-500/10 border border-emerald-500/30 flex items-center justify-center text-emerald-400">
                  <Sparkles className="w-4 h-4" />
                </div>
                <div>
                  <h3 className="text-lg font-bold text-white">Start Research Task</h3>
                  <p className="text-xs text-slate-400">Configure parameters for Multi-Agent analysis</p>
                </div>
              </div>
              <button
                onClick={() => setIsResearchModalOpen(false)}
                className="p-1 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 transition-colors"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleLaunchResearch} className="space-y-4">
              {/* Selected Stock Info */}
              <div className="p-3 rounded-xl bg-[#101722] border border-[#1c2533] flex items-center justify-between">
                <div>
                  <span className="text-xs text-slate-400">Target Asset</span>
                  <div className="font-bold text-white text-base">{researchForm.ticker}</div>
                </div>
                {researchForm.company_name && (
                  <span className="text-xs text-slate-300 max-w-[200px] truncate text-right">
                    {researchForm.company_name}
                  </span>
                )}
              </div>

              {/* Market Selection */}
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1.5 flex items-center gap-1.5">
                  <Globe className="w-3.5 h-3.5 text-slate-400" />
                  <span>Market / Exchange</span>
                </label>
                <select
                  value={researchForm.market}
                  onChange={(e) => setResearchForm({ ...researchForm, market: e.target.value })}
                  className="w-full px-3.5 py-2.5 bg-[#111620] border border-[#1e293b] rounded-lg text-sm text-white focus:outline-none focus:border-emerald-500"
                >
                  <option value="NSE">NSE – National Stock Exchange of India</option>
                  <option value="BSE">BSE – BSE Ltd., India</option>
                  <option value="NASDAQ">NASDAQ – US Stock Exchange</option>
                  <option value="NYSE">NYSE – New York Stock Exchange</option>
                </select>
              </div>

              {/* USD Currency Notice — shown when NASDAQ or NYSE is selected */}
              {isUSMarket(researchForm.market) && (
                <div className="flex items-start gap-2.5 p-3 rounded-xl bg-amber-950/30 border border-amber-500/30">
                  <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
                  <p className="text-xs text-amber-300 leading-relaxed">
                    <span className="font-semibold text-amber-200">Currency Notice:</span> This stock is on a US exchange ({researchForm.market}).
                    All prices and financial data are quoted in <span className="font-bold text-white">US Dollars (USD $)</span>.
                  </p>
                </div>
              )}

              {/* Analysis Period */}
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1.5 flex items-center gap-1.5">
                  <Calendar className="w-3.5 h-3.5 text-slate-400" />
                  <span>Analysis Period</span>
                </label>
                <select
                  value={researchForm.requested_period}
                  onChange={(e) => setResearchForm({ ...researchForm, requested_period: e.target.value })}
                  className="w-full px-3.5 py-2.5 bg-[#111620] border border-[#1e293b] rounded-lg text-sm text-white focus:outline-none focus:border-emerald-500"
                >
                  <option value="1 Month">1 Month</option>
                  <option value="3 Months">3 Months</option>
                  <option value="6 Months">6 Months</option>
                  <option value="1 Year">1 Year</option>
                  <option value="5 Years">5 Years</option>
                </select>
              </div>

              {/* Action Buttons */}
              <div className="pt-2 flex items-center justify-end gap-3">
                <button
                  type="button"
                  onClick={() => setIsResearchModalOpen(false)}
                  className="px-4 py-2.5 rounded-lg border border-[#1e293b] text-xs font-medium text-slate-300 hover:text-white hover:bg-slate-800 transition-colors"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={launchingResearch}
                  className="px-5 py-2.5 rounded-lg bg-[#00a86b] hover:bg-[#00ba77] text-white text-xs font-semibold flex items-center gap-2 shadow-lg shadow-emerald-900/30 transition-all disabled:opacity-60"
                >
                  {launchingResearch ? (
                    <>
                      <Loader2 className="w-4 h-4 animate-spin" />
                      <span>Saving Task...</span>
                    </>
                  ) : (
                    <>
                      <Sparkles className="w-4 h-4" />
                      <span>Launch Research Task</span>
                    </>
                  )}
                </button>
              </div>
            </form>

          </div>
        </div>
      )}

      {/* ── FULL SIZE WINDOW: View Generated Research Report ── */}
      {isReportModalOpen && (
        <div className="fixed inset-0 z-50 bg-[#090d14] flex flex-col w-screen h-screen overflow-hidden">

          {/* Top Full-Width Navigation Bar */}
          <div className="flex items-center justify-between px-5 sm:px-8 py-3.5 border-b border-[#1c2533] bg-[#0b0f15] shrink-0">
            <div className="flex items-center gap-3">
              <button
                onClick={() => {
                  setIsReportModalOpen(false);
                  setPdfNotice(false);
                }}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-[#141b25] hover:bg-[#1a2332] text-xs font-semibold text-slate-200 border border-[#222e40] transition-colors"
              >
                <span>← Back to Dashboard</span>
              </button>
              <div className="h-6 w-px bg-[#1c2533] mx-1" />
              <div className="w-9 h-9 rounded-xl bg-emerald-500/10 border border-emerald-500/30 flex items-center justify-center text-emerald-400">
                <FileText className="w-4 h-4" />
              </div>
              <div>
                <h3 className="text-base sm:text-lg font-bold text-white flex items-center gap-2">
                  <span>{selectedTask?.ticker}</span>
                  <span className="text-xs px-2 py-0.5 rounded-full bg-emerald-950/80 text-emerald-300 border border-emerald-500/30">
                    Report Complete
                  </span>
                </h3>
                <p className="text-xs text-slate-400">
                  {selectedTask?.company_name} • {selectedTask?.market} ({selectedTask?.requested_period})
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2.5 flex-wrap">
              {/* Option to delete research report individually */}
              {selectedTask?.task_id && (
                <button
                  type="button"
                  onClick={() => handleDeleteResearch(selectedTask.task_id)}
                  className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-red-950/40 hover:bg-red-900/50 text-red-300 border border-red-500/30 text-xs font-semibold transition-colors"
                  title="Delete this research report"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                  <span className="hidden sm:inline">Delete Report</span>
                </button>
              )}

              {/* Download PDF Button (opens checklist popup) */}
              <button
                type="button"
                onClick={() => openExportChecklist('pdf')}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-red-950/40 hover:bg-red-900/50 text-xs font-semibold text-red-300 border border-red-500/30 hover:border-red-500/50 transition-colors shadow-sm"
                title="Select sections and download formatted PDF report"
              >
                <FileDown className="w-3.5 h-3.5 text-red-400" />
                <span className="hidden sm:inline">Download PDF</span>
              </button>

              {/* Download Excel (.xlsx) Button */}
              <button
                type="button"
                onClick={handleDownloadExcel}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-cyan-950/40 hover:bg-cyan-900/50 text-xs font-semibold text-cyan-300 border border-cyan-500/30 hover:border-cyan-500/50 transition-colors shadow-sm"
                title="Download validated structured Excel workbook (.xlsx)"
              >
                <Download className="w-3.5 h-3.5 text-cyan-400" />
                <span className="hidden sm:inline">Excel (.xlsx)</span>
              </button>

              {/* Download Markdown Report Button (opens checklist popup) */}
              <button
                type="button"
                onClick={() => openExportChecklist('markdown')}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-emerald-500/20 hover:bg-emerald-500/30 text-xs font-semibold text-emerald-300 border border-emerald-500/40 transition-colors shadow-sm"
                title="Download report as Markdown (.md)"
              >
                <Download className="w-3.5 h-3.5 text-emerald-400" />
                <span className="hidden sm:inline">Markdown</span>
              </button>
            </div>
          </div>

          {/* Full-Screen Scrollable Body */}
          <div className="flex-1 overflow-y-auto px-4 sm:px-6 lg:px-10 py-6 bg-[#090d14]">
            <div className="w-full space-y-6 text-xs sm:text-sm">

              {/* Metadata Badges */}
              <div className="flex items-center gap-2.5 text-xs text-slate-400 flex-wrap pb-2 border-b border-[#141d2a]">
                <span className="flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-[#121924] border border-[#1e293b] text-emerald-300 font-medium">
                  <Calendar className="w-3.5 h-3.5 text-emerald-400" />
                  <span>Generated: <strong className="text-white">{new Date(activeReport?.created_at || selectedTask?.created_at).toLocaleDateString('en-US', { year: 'numeric', month: 'short', day: 'numeric' })}</strong></span>
                </span>
                <span className="flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-[#121924] border border-[#1e293b] text-slate-300 font-medium">
                  <Database className="w-3.5 h-3.5 text-emerald-400" />
                  <span>Source: <strong className="text-white">yfinance API</strong></span>
                </span>
                <span className="flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-[#121924] border border-[#1e293b] text-slate-300 font-mono">
                  <Clock className="w-3.5 h-3.5 text-cyan-400" />
                  <span>Retrieved: {new Date(selectedTask?.created_at).toLocaleString()}</span>
                </span>
              </div>

              {loadingReport ? (
                <div className="flex items-center justify-center py-16 gap-3 text-slate-400">
                  <Loader2 className="w-6 h-6 text-emerald-400 animate-spin" />
                  <span>Loading report from database...</span>
                </div>
              ) : activeReport ? (
                <>
                  {/* Executive Summary */}
                  <div className="p-4 sm:p-5 rounded-2xl bg-[#0c121c] border border-emerald-500/25 space-y-3 shadow-md">
                    <div className="flex items-center justify-between border-b border-[#182333] pb-2.5">
                      <div className="flex items-center gap-2">
                        <div className="w-7 h-7 rounded-lg bg-emerald-500/10 border border-emerald-500/25 flex items-center justify-center text-emerald-400">
                          <Sparkles className="w-3.5 h-3.5" />
                        </div>
                        <h4 className="text-xs font-bold text-emerald-400 uppercase tracking-wider">
                          Executive Synthesis
                        </h4>
                      </div>
                      <div className="flex items-center gap-2">
                        {isUSMarket(selectedTask?.market) && (
                          <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-amber-500/15 text-amber-300 border border-amber-500/30">
                            USD ($)
                          </span>
                        )}
                        <span className="text-[10px] font-medium text-slate-400 bg-[#141b25] px-2 py-0.5 rounded-md border border-[#222e40]">
                          {selectedTask?.requested_period}
                        </span>
                      </div>
                    </div>

                    {/* US Currency Notice Callout */}
                    {(isUSMarket(selectedTask?.market) || activeReport.summary?.includes('Currency Notice')) && (
                      <div className="flex items-start gap-2.5 p-3 rounded-xl bg-amber-950/25 border border-amber-500/30 text-xs text-amber-300/90 leading-relaxed">
                        <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
                        <div>
                          <span className="font-semibold text-amber-200">US Market Currency Notice: </span>
                          <span>
                            All valuation multiples, historical prices, and financial metrics for {selectedTask?.ticker} are quoted in <strong className="text-white">US Dollars ($ USD)</strong>.
                          </span>
                        </div>
                      </div>
                    )}

                    {/* Clean Synthesis Narrative */}
                    <p className="text-slate-200 text-xs sm:text-sm leading-relaxed font-normal">
                      {activeReport.summary
                        .replace(/\*\*⚠️ Currency Notice.*?\*\*\.?/gs, '')
                        .replace(/All valuation multiples and metrics for .*? are denominated in \*\*US Dollars \(\$ USD\)\*\*\.?/gs, '')
                        .replace(/\*\*/g, '')
                        .trim()}
                    </p>
                  </div>

                  {/* Multi-Agent Breakdown Rendered via StructuredReportViewer */}
                  <div className="space-y-3">
                    <div className="flex items-center justify-between">
                      <h4 className="text-xs font-bold text-slate-200 uppercase tracking-wider">
                        Research Findings
                      </h4>
                      <span className="text-[11px] text-slate-400">
                        AI-Powered Research Report
                      </span>
                    </div>
                    <StructuredReportViewer
                      content={activeReport.report_content}
                      agentData={activeReport.agent_data}
                      previousReport={previousReport}
                    />
                  </div>

                  {/* Limitations and Disclaimer */}
                  <div className="p-3.5 rounded-xl bg-[#141312] border border-amber-900/30 text-amber-300/80 text-xs flex items-start gap-2.5">
                    <AlertCircle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
                    <div>
                      <span className="font-semibold text-amber-300 block mb-0.5">Disclaimer & Limitations</span>
                      <p className="text-slate-400 leading-normal">
                        {activeReport.limitations}
                      </p>
                    </div>
                  </div>
                </>
              ) : (
                <div className="text-center py-10 text-slate-400">
                  Could not load report content.
                </div>
              )}
            </div>
          </div>

          {/* Full-Screen Footer Bar */}
          <div className="px-6 py-3 border-t border-[#1c2533] bg-[#0b0f15] flex items-center justify-between text-xs text-slate-400 shrink-0">
            <div className="flex items-center gap-2">
              <span>Research Report • {selectedTask?.ticker}</span>
              <span>•</span>
              <span>Source: <strong className="text-white">yfinance API</strong></span>
            </div>
          </div>

        </div>
      )}

      {/* ── MODAL 4: Fundamental Analysis Agent Screen ── */}
      <FundamentalAnalysisModal
        isOpen={isFundamentalModalOpen}
        onClose={() => setIsFundamentalModalOpen(false)}
        initialTicker={fundamentalTicker || (preferences.preferred_market === 'NASDAQ' || preferences.preferred_market === 'NYSE' ? 'AAPL' : 'INFY.NS')}
        preferredMarket={preferences.preferred_market}
      />

      {/* ── MODAL 5: Technical Analysis Agent Screen ── */}
      <TechnicalAnalysisModal
        isOpen={isTechnicalModalOpen}
        onClose={() => setIsTechnicalModalOpen(false)}
        initialTicker={technicalTicker || (preferences.preferred_market === 'NASDAQ' || preferences.preferred_market === 'NYSE' ? 'AAPL' : 'INFY.NS')}
        initialWatchlistId={activeWatchlistId}
      />

      {/* ── MODAL 6: News & Sentiment Analysis Agent Screen ── */}
      <NewsSentimentModal
        isOpen={isNewsModalOpen}
        onClose={() => setIsNewsModalOpen(false)}
        initialTicker={newsTicker || (preferences.preferred_market === 'NASDAQ' || preferences.preferred_market === 'NYSE' ? 'AAPL' : 'INFY.NS')}
      />

      {/* ── MODAL 7: Risk Analysis Agent Screen ── */}
      <RiskAnalysisModal
        isOpen={isRiskModalOpen}
        onClose={() => setIsRiskModalOpen(false)}
        initialTicker={riskTicker || (preferences.preferred_market === 'NASDAQ' || preferences.preferred_market === 'NYSE' ? 'AAPL' : 'INFY.NS')}
        initialWatchlistId={activeWatchlistId}
      />

      {/* ── MODAL 8: Live LangGraph Supervisor Orchestration Popup (Module 7) ── */}
      {isOrchestrationOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80">
          <div className="w-full max-w-2xl bg-[#0b0f15] border border-cyan-500/40 rounded-3xl p-6 shadow-2xl space-y-5">
            <div className="flex items-start justify-between gap-4">
              <div>
                <div className="flex items-center gap-2">
                  <span className="px-2 py-0.5 rounded-md text-[10px] font-bold bg-cyan-500/15 text-cyan-300 border border-cyan-500/30">
                    LANGGRAPH SUPERVISOR
                  </span>
                  <span className="text-xs font-mono text-slate-400">
                    {researchForm.ticker} • {researchForm.market} • {researchForm.requested_period}
                  </span>
                </div>
                <h3 className="text-lg font-bold text-white mt-1.5">
                  {orchPhase === 'running'
                    ? 'Orchestrating Multi-Agent Research Pipeline...'
                    : orchPhase === 'completed'
                    ? 'Research Orchestration Complete'
                    : 'Orchestration Interrupted'}
                </h3>
              </div>
              <div className="text-right">
                <div className="text-[11px] text-slate-400">Elapsed Time</div>
                <div className="text-base font-mono font-bold text-cyan-300">
                  {orchPhase === 'completed' && orchReport?.agent_data?.supervisor?.total_duration_sec
                    ? `${orchReport.agent_data.supervisor.total_duration_sec}s`
                    : `${orchElapsed.toFixed(1)}s`}
                </div>
              </div>
            </div>

            {/* Live 6-Step Pipeline */}
            <div className="space-y-2">
              {[
                { key: 'plan', label: '1. Parse Request & Plan Research Steps', agentKey: null },
                { key: 'fundamental', label: '2. Fundamental Analysis Agent', agentKey: 'fundamental' },
                { key: 'technical', label: '3. Technical Analysis Agent', agentKey: 'technical' },
                { key: 'news', label: '4. News & Sentiment Analysis Agent', agentKey: 'news' },
                { key: 'risk', label: '5. Risk Analysis & Conflict Detection', agentKey: 'risk' },
                { key: 'excel', label: '6. Excel Validation & Final Report (PDF)', agentKey: null },
              ].map((step, idx) => {
                const sup = orchReport?.agent_data?.supervisor;
                const agentStatus = step.agentKey ? sup?.agent_statuses?.[step.agentKey] : null;
                const agentDur = step.agentKey ? sup?.durations_sec?.[step.agentKey] : null;
                const agentAtt = step.agentKey ? sup?.attempts?.[step.agentKey] : null;
                const isDone = orchPhase === 'completed' || idx < orchStepIdx;
                const isActive = orchPhase === 'running' && idx === orchStepIdx;

                return (
                  <div
                    key={step.key}
                    className={`flex items-center justify-between px-3.5 py-2.5 rounded-xl border text-xs ${
                      isActive
                        ? 'bg-cyan-500/10 border-cyan-500/40 text-white'
                        : isDone
                        ? 'bg-[#080c12] border-[#1c2533] text-slate-200'
                        : 'bg-[#080c12]/60 border-[#141c28] text-slate-500'
                    }`}
                  >
                    <div className="flex items-center gap-2.5">
                      {isActive ? (
                        <Loader2 className="w-4 h-4 text-cyan-400 animate-spin shrink-0" />
                      ) : isDone ? (
                        <CheckCircle2 className={`w-4 h-4 shrink-0 ${agentStatus === 'Unavailable' ? 'text-amber-400' : 'text-emerald-400'}`} />
                      ) : (
                        <Clock className="w-4 h-4 text-slate-600 shrink-0" />
                      )}
                      <span className="font-medium">{step.label}</span>
                    </div>

                    <div className="flex items-center gap-2 font-mono text-[11px]">
                      {agentAtt != null && <span className="text-slate-400">Try {agentAtt}</span>}
                      {agentDur != null && <span className="text-cyan-300 font-bold">{agentDur}s</span>}
                      {orchPhase === 'completed' && (
                        <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                          agentStatus === 'Unavailable'
                            ? 'bg-amber-500/15 text-amber-300'
                            : 'bg-emerald-500/15 text-emerald-300'
                        }`}>
                          {agentStatus || 'Completed'}
                        </span>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>

            {orchError && (
              <div className="p-3 rounded-xl bg-red-500/10 border border-red-500/30 text-xs text-red-300">
                {orchError}
              </div>
            )}

            {/* Footer Actions */}
            <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-[#1c2533]">
              <button
                type="button"
                onClick={() => setIsOrchestrationOpen(false)}
                className="px-4 py-2 rounded-xl text-xs font-semibold bg-[#121924] hover:bg-[#1a2332] text-slate-300 border border-[#232f42]"
              >
                {orchPhase === 'running' ? 'Run in Background' : 'Close'}
              </button>

              {orchPhase === 'completed' && orchTask && (
                <div className="flex items-center gap-2.5">
                  <button
                    type="button"
                    onClick={async () => {
                      const blobData = await dashboardService.downloadResearchExcel(orchTask.task_id);
                      const blob = new Blob([blobData], {
                        type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                      });
                      const url = URL.createObjectURL(blob);
                      const link = document.createElement('a');
                      link.href = url;
                      link.setAttribute('download', `${orchTask.ticker}_Research_Report.xlsx`);
                      document.body.appendChild(link);
                      link.click();
                      document.body.removeChild(link);
                      URL.revokeObjectURL(url);
                    }}
                    className="flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold bg-cyan-500/20 hover:bg-cyan-500/30 text-cyan-300 border border-cyan-500/40"
                  >
                    <Download className="w-3.5 h-3.5" />
                    <span>Download Excel (.xlsx)</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setSelectedTask(orchTask);
                      setActiveReport(orchReport);
                      setIsOrchestrationOpen(false);
                      setIsReportModalOpen(true);
                    }}
                    className="flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-semibold bg-emerald-500 hover:bg-emerald-400 text-black"
                  >
                    <FileText className="w-3.5 h-3.5" />
                    <span>View Report &amp; PDF</span>
                  </button>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* ── MODAL 9: Report Export Section Checklist Popup (Module 8) ── */}
      {isExportModalOpen && (
        <div className="fixed inset-0 z-[60] flex items-center justify-center p-4 bg-black/80">
          <div className="w-full max-w-lg bg-[#0b0f15] border border-emerald-500/40 rounded-3xl p-6 shadow-2xl space-y-4">
            <div className="flex items-start justify-between gap-3">
              <div>
                <span className="px-2 py-0.5 rounded-md text-[10px] font-bold bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                  CUSTOM {exportFormat === 'pdf' ? 'PDF' : 'MARKDOWN'} EXPORT
                </span>
                <h3 className="text-lg font-bold text-white mt-1.5">
                  Choose Report Sections to Include
                </h3>
                <p className="text-xs text-slate-400 mt-0.5">
                  Select which findings to export. Supporting sources and data limitations are mandatory and locked.
                </p>
              </div>
            </div>

            <div className="flex items-center justify-end gap-2 text-[11px]">
              <button
                type="button"
                onClick={() => setAllOptionalExportSections(true)}
                className="px-2.5 py-1 rounded-lg bg-[#121924] hover:bg-[#1a2332] text-emerald-300 border border-[#232f42] font-semibold"
              >
                Select All
              </button>
              <button
                type="button"
                onClick={() => setAllOptionalExportSections(false)}
                className="px-2.5 py-1 rounded-lg bg-[#121924] hover:bg-[#1a2332] text-slate-300 border border-[#232f42] font-semibold"
              >
                Clear Optional
              </button>
            </div>

            <div className="space-y-2 max-h-80 overflow-y-auto pr-1">
              {EXPORT_SECTION_ITEMS.map((item) => {
                const isChecked = item.locked ? true : !!selectedExportSections[item.key];
                return (
                  <label
                    key={item.key}
                    onClick={(e) => {
                      if (item.locked) {
                        e.preventDefault();
                      }
                    }}
                    className={`flex items-center justify-between gap-3 px-3.5 py-2.5 rounded-xl border text-xs transition-colors ${
                      item.locked
                        ? 'bg-amber-500/10 border-amber-500/35 cursor-not-allowed'
                        : isChecked
                        ? 'bg-emerald-500/10 border-emerald-500/35 cursor-pointer hover:bg-emerald-500/15'
                        : 'bg-[#080c12] border-[#1c2533] cursor-pointer hover:border-slate-600'
                    }`}
                  >
                    <div className="flex items-center gap-2.5">
                      <input
                        type="checkbox"
                        checked={isChecked}
                        disabled={item.locked}
                        onChange={() => toggleExportSection(item.key)}
                        className="w-4 h-4 accent-emerald-500 rounded cursor-pointer disabled:cursor-not-allowed"
                      />
                      <span className={`font-medium ${isChecked ? 'text-white' : 'text-slate-400'}`}>
                        {item.label}
                      </span>
                    </div>
                    <span className={`text-[10px] font-bold px-2 py-0.5 rounded shrink-0 ${
                      item.locked
                        ? 'bg-amber-500/20 text-amber-300 border border-amber-500/40'
                        : 'bg-[#121924] text-slate-300 border border-[#232f42]'
                    }`}>
                      {item.locked ? 'Locked • Required' : item.tag}
                    </span>
                  </label>
                );
              })}
            </div>

            <div className="flex items-center justify-between gap-3 pt-2 border-t border-[#1c2533]">
              <button
                type="button"
                onClick={() => setIsExportModalOpen(false)}
                className="px-4 py-2 rounded-xl text-xs font-semibold bg-[#121924] hover:bg-[#1a2332] text-slate-300 border border-[#232f42]"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleConfirmExport}
                className={`flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-semibold ${
                  exportFormat === 'pdf'
                    ? 'bg-red-500 hover:bg-red-400 text-white'
                    : 'bg-emerald-500 hover:bg-emerald-400 text-black'
                }`}
              >
                {exportFormat === 'pdf' ? <FileDown className="w-3.5 h-3.5" /> : <Download className="w-3.5 h-3.5" />}
                <span>Download {exportFormat === 'pdf' ? 'Selected PDF' : 'Selected Markdown'}</span>
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Footer */}
      <footer className="w-full bg-[#070a0e] border-t border-[#1c2533] py-4 mt-8">
        <div className="w-full px-4 sm:px-6 lg:px-10 flex flex-col sm:flex-row items-center justify-between gap-2 text-xs text-slate-400">
          <div>
            <span className="font-bold text-slate-200">Multi-Agent Stock Research Analyst</span>
            <span className="mx-2 text-slate-600">|</span>
            <span>AI-Powered Stock Research and Analysis Platform.</span>
          </div>
          <div className="flex items-center gap-1.5 text-emerald-400 font-medium">
            <TrendingUp className="w-3.5 h-3.5 text-emerald-400" />
            <span>Research Smarter. Invest Better.</span>
          </div>
        </div>
      </footer>
    </div>
  );
};

export default Dashboard;
