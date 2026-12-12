import { useCallback, useEffect, useState } from "react";
import API from "../services/api";
import jsPDF from "jspdf";
import NewsSentimentAnalysis from "./NewsSentimentAnalysis";
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ReferenceLine,
} from "recharts";

// Safely parse the research report JSON
function parseReportContent(reportContent) {
  if (!reportContent) return null;

  try {
    return typeof reportContent === "string"
      ? JSON.parse(reportContent)
      : reportContent;
  } catch (error) {
    console.error("Failed to parse research report:", error);
    return null;
  }
}

// Format financial numbers
function formatNumber(value) {
  if (value === null || value === undefined || value === "") {
    return "N/A";
  }

  const number = Number(value);

  if (!Number.isFinite(number)) return "N/A";

  return number.toLocaleString("en-US", {
    maximumFractionDigits: 2,
  });
}

// Format percentage values
function formatPercentage(value) {
  return value === null || value === undefined || value === ""
    ? "N/A"
    : `${formatNumber(value)}%`;
}

// Extract technical analysis metrics from the readable report

function extractTechnicalMetrics(technicalReport) {
  if (!technicalReport || typeof technicalReport !== "string") {
    return {};
  }

  const lines = technicalReport.split("\n");

  const getValue = (...labels) => {
    for (const label of labels) {
      const normalizedLabel = label.toLowerCase().trim();

      const line = lines.find((item) => {
        const normalizedLine = item.toLowerCase().trim();

        return (
          normalizedLine.startsWith(normalizedLabel + ":") ||
          normalizedLine.startsWith(normalizedLabel + " ")
        );
      });

      if (line) {
        const colonIndex = line.indexOf(":");

        if (colonIndex !== -1) {
          return line.substring(colonIndex + 1).trim() || "N/A";
        }

        const labelIndex = line.toLowerCase().indexOf(normalizedLabel);

        return (
          line.substring(labelIndex + normalizedLabel.length).trim() || "N/A"
        );
      }
    }

    return "N/A";
  };

  return {
    currentPrice: getValue("Current Price"),
    periodReturn: getValue("Period Return"),
    averagePrice: getValue("Average Close", "Average Closing Price"),
    highestPrice: getValue("Highest Close", "Highest Closing Price"),
    lowestPrice: getValue("Lowest Close", "Lowest Closing Price"),
    sma20: getValue("SMA 20 (Short-term)", "SMA 20"),
    sma50: getValue("SMA 50 (Medium-term)", "SMA 50"),
    ema20: getValue("EMA 20 (Short-term)", "EMA 20"),
    ema50: getValue("EMA 50 (Medium-term)", "EMA 50"),
    rsi: getValue("RSI 14", "RSI (14)"),
    macd: getValue("MACD"),
    macdSignal: getValue("MACD Signal"),
    macdHistogram: getValue("MACD Histogram"),

    // Average trading volume
    averageVolume: getValue(
      "Average Volume",
      "Average Trading Volume",
      "Mean Volume",
    ),

    trend: getValue("Trend Classification", "Trend"),
    volatility: getValue("Daily Return Volatility", "Daily Volatility"),
    risk: getValue("Risk Classification", "Risk"),
    signal: getValue("Analytical Signal", "Signal"),
    interpretation: getValue("Overall Interpretation", "Interpretation"),
    bullishConditions: getValue("Bullish Conditions"),
    bearishConditions: getValue("Bearish Conditions"),

    // Historical record count
    totalRecords: getValue(
      "Total Historical Records",
      "Total Records",
      "Historical Records",
      "Number of Records",
      "Total Data Points",
    ),
  };
}

// Safely get the first available property from an object
function getFirstValue(object, keys) {
  if (!object) return null;

  for (const key of keys) {
    if (
      object[key] !== undefined &&
      object[key] !== null &&
      object[key] !== ""
    ) {
      return object[key];
    }
  }

  return null;
}

// Convert a value into a valid chart number
function chartNumber(value) {
  if (value === null || value === undefined || value === "") {
    return null;
  }

  const number = Number(value);
  return Number.isFinite(number) ? number : null;
}

// Normalize chart data to handle different backend field names
function normalizeTechnicalChartData(chartData) {
  if (!Array.isArray(chartData)) return [];

  return chartData.map((item) => ({
    date: item.date || item.datetime || "",
    close: chartNumber(
      getFirstValue(item, ["close", "Close", "closing_price"]),
    ),
    sma_20: chartNumber(getFirstValue(item, ["sma_20", "sma20", "SMA_20"])),
    sma_50: chartNumber(getFirstValue(item, ["sma_50", "sma50", "SMA_50"])),
    ema_20: chartNumber(getFirstValue(item, ["ema_20", "ema20", "EMA_20"])),
    ema_50: chartNumber(getFirstValue(item, ["ema_50", "ema50", "EMA_50"])),
    rsi: chartNumber(getFirstValue(item, ["rsi", "rsi_14", "RSI", "RSI_14"])),
    macd: chartNumber(getFirstValue(item, ["macd", "MACD"])),
    macd_signal: chartNumber(
      getFirstValue(item, [
        "macd_signal",
        "signal",
        "macdSignal",
        "MACD_signal",
      ]),
    ),
    macd_histogram: chartNumber(
      getFirstValue(item, [
        "macd_histogram",
        "histogram",
        "macdHistogram",
        "MACD_histogram",
      ]),
    ),
  }));
}

// Convert report data into readable PDF lines
function flattenForPdf(value, indent = 0) {
  const lines = [];
  const spacing = " ".repeat(indent);

  if (value === null || value === undefined) {
    return [`${spacing}N/A`];
  }

  if (Array.isArray(value)) {
    if (value.length === 0) {
      return [`${spacing}No data available.`];
    }

    value.forEach((item, index) => {
      lines.push(`${spacing}Item ${index + 1}:`);
      lines.push(...flattenForPdf(item, indent + 2));
    });

    return lines;
  }

  if (typeof value === "object") {
    Object.entries(value).forEach(([key, item]) => {
      if (item !== null && typeof item === "object") {
        lines.push(`${spacing}${key.replaceAll("_", " ")}:`);
        lines.push(...flattenForPdf(item, indent + 2));
      } else {
        lines.push(`${spacing}${key.replaceAll("_", " ")}: ${item ?? "N/A"}`);
      }
    });

    return lines;
  }

  return [`${spacing}${value}`];
}

// Format technical condition values
function formatConditionValue(value) {
  if (value === null || value === undefined || value === "") {
    return "N/A";
  }

  if (typeof value === "object") {
    return JSON.stringify(value);
  }

  return String(value);
}

function ResearchHistory() {
  const [researchTasks, setResearchTasks] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [selectedReport, setSelectedReport] = useState(null);
  const [deletingId, setDeletingId] = useState(null);

  // Fetch research history
  const fetchResearchHistory = useCallback(async (showError = true) => {
    try {
      const response = await API.get("/research/tasks");

      setResearchTasks(Array.isArray(response.data) ? response.data : []);

      setError("");
    } catch (err) {
      console.error("Failed to fetch research history:", err);

      if (showError) {
        setError("Unable to load research history.");
      }
    } finally {
      setLoading(false);
    }
  }, []);

  // Initial fetch and research update event
  useEffect(() => {
    fetchResearchHistory();

    window.addEventListener("researchHistoryUpdated", fetchResearchHistory);

    return () => {
      window.removeEventListener(
        "researchHistoryUpdated",
        fetchResearchHistory,
      );
    };
  }, [fetchResearchHistory]);

  // Check whether any research task is still running
  const hasActiveTasks = researchTasks.some((task) => {
    const status = String(task.status || "").toLowerCase();

    return status === "pending" || status === "processing";
  });

  // Automatically refresh active research tasks every 4 seconds
  useEffect(() => {
    if (!hasActiveTasks) return;

    const pollingInterval = setInterval(() => {
      fetchResearchHistory(false);
    }, 4000);

    return () => {
      clearInterval(pollingInterval);
    };
  }, [hasActiveTasks, fetchResearchHistory]);

  // Parse selected report
  const selectedReportData = selectedReport
    ? parseReportContent(selectedReport.report_content)
    : null;

  const technicalAnalysis = selectedReportData?.technical_analysis || "";

  // Structured technical analysis data
  const technicalAnalysisData =
    selectedReportData?.technical_analysis_data || null;

  // Normalize historical chart data
  const technicalChartData = normalizeTechnicalChartData(
    technicalAnalysisData?.chart_data,
  );

  // Technical conditions
  const technicalConditions = Array.isArray(
    technicalAnalysisData?.technical_conditions,
  )
    ? technicalAnalysisData.technical_conditions
    : [];

  const fundamentalAnalysis = selectedReportData?.fundamental_analysis || null;
  console.log(
    "FUNDAMENTAL ANALYSIS DATA:",
    selectedReportData?.fundamental_analysis,
  );
  const latestRevenue = Array.isArray(fundamentalAnalysis?.revenue_analysis)
    ? fundamentalAnalysis.revenue_analysis.slice(-1)[0] || {}
    : {};

  const latestProfitability = Array.isArray(
    fundamentalAnalysis?.profitability_analysis,
  )
    ? fundamentalAnalysis.profitability_analysis.slice(-1)[0] || {}
    : {};

  const latestStability = Array.isArray(
    fundamentalAnalysis?.financial_stability,
  )
    ? fundamentalAnalysis.financial_stability.slice(-1)[0] || {}
    : {};

  const latestCashFlow = Array.isArray(fundamentalAnalysis?.cash_flow_analysis)
    ? fundamentalAnalysis.cash_flow_analysis.slice(-1)[0] || {}
    : {};

  const valuation = fundamentalAnalysis?.valuation_analysis || {};

  const historicalPerformance =
    fundamentalAnalysis?.historical_performance || {};

  const fundamentalInterpretation = fundamentalAnalysis?.interpretation || {};

  const peerComparison = selectedReportData?.peer_comparison || null;
  const newsSentimentAnalysis =
    selectedReportData?.news_sentiment_analysis || null;

  const selectedMetrics = extractTechnicalMetrics(technicalAnalysis);

  // Structured technical indicator cards
  const technicalMetrics = technicalAnalysisData
    ? [
        {
          label: "Current Price",
          value: formatNumber(technicalAnalysisData.current_price),
        },
        {
          label: "SMA 20",
          value: formatNumber(technicalAnalysisData.sma_20),
        },
        {
          label: "SMA 50",
          value: formatNumber(technicalAnalysisData.sma_50),
        },
        {
          label: "EMA 20",
          value: formatNumber(technicalAnalysisData.ema_20),
        },
        {
          label: "EMA 50",
          value: formatNumber(technicalAnalysisData.ema_50),
        },
        {
          label: "RSI (14)",
          value: formatNumber(technicalAnalysisData.rsi_14),
        },
        {
          label: "MACD",
          value: formatNumber(technicalAnalysisData.macd),
        },
        {
          label: "MACD Signal",
          value: formatNumber(technicalAnalysisData.macd_signal),
        },
        {
          label: "MACD Histogram",
          value: formatNumber(technicalAnalysisData.macd_histogram),
        },
        {
          label: "Daily Volatility",
          value: formatPercentage(technicalAnalysisData.volatility),
        },
      ]
    : [];

  // Download research report as PDF
  const downloadResearchReport = (task) => {
    const doc = new jsPDF();

    const pageWidth = doc.internal.pageSize.getWidth();
    const pageHeight = doc.internal.pageSize.getHeight();

    const margin = 20;
    const contentWidth = pageWidth - margin * 2;

    let yPosition = 25;

    const reportData = parseReportContent(task.report_content);

    const addText = (text, fontSize = 10, bold = false) => {
      doc.setFontSize(fontSize);
      doc.setFont("helvetica", bold ? "bold" : "normal");

      const wrappedLines = doc.splitTextToSize(String(text), contentWidth);

      wrappedLines.forEach((line) => {
        if (yPosition > pageHeight - 20) {
          doc.addPage();
          yPosition = 20;
        }

        doc.text(line, margin, yPosition);
        yPosition += fontSize * 0.45 + 2;
      });
    };

    const addSection = (heading, content) => {
      yPosition += 5;
      addText(heading, 14, true);
      yPosition += 2;

      if (content === null || content === undefined) {
        addText("Data unavailable.");
      } else if (typeof content === "string") {
        content.split("\n").forEach((line) => {
          addText(line || " ");
        });
      } else {
        flattenForPdf(content).forEach((line) => {
          addText(line);
        });
      }
    };

    addText("AI STOCK RESEARCH REPORT", 20, true);
    yPosition += 4;

    addText(task.company_name, 15, true);
    addText(`Ticker: ${task.ticker}`);
    addText(`Market: ${task.market}`);
    addText(`Analysis Period: ${task.analysis_period}`);
    addText(`Generated: ${new Date(task.research_date).toLocaleDateString()}`);

    doc.setDrawColor(200, 200, 200);
    doc.line(margin, yPosition + 2, pageWidth - margin, yPosition + 2);

    yPosition += 10;

    if (reportData) {
      addSection("Technical Analysis", reportData.technical_analysis);

      addSection("Technical Indicators", reportData.technical_analysis_data);

      addSection("Fundamental Analysis", reportData.fundamental_analysis);

      addSection("Peer Comparison", reportData.peer_comparison);
      addSection(
        "News and Sentiment Analysis",
        reportData.news_sentiment_analysis,
      );
    } else {
      addSection(
        "Research Report",
        task.report_content || "No report content available.",
      );
    }

    doc.save(`${task.ticker}_Research_Report.pdf`);
  };

  // Delete one research report
  const deleteResearchReport = async (researchId) => {
    const confirmed = window.confirm(
      "Are you sure you want to delete this research report?",
    );

    if (!confirmed) return;

    try {
      setDeletingId(researchId);

      await API.delete(`/research/tasks/${researchId}`);

      setResearchTasks((previousTasks) =>
        previousTasks.filter((task) => task.research_id !== researchId),
      );

      if (selectedReport?.research_id === researchId) {
        setSelectedReport(null);
      }
    } catch (error) {
      console.error("Failed to delete research report:", error);
      alert("Unable to delete research report. Please try again.");
    } finally {
      setDeletingId(null);
    }
  };

  // Delete all research history
  const deleteAllResearchHistory = async () => {
    if (researchTasks.length === 0) return;

    const confirmed = window.confirm(
      "Are you sure you want to permanently delete ALL your research history? This action cannot be undone.",
    );

    if (!confirmed) return;

    try {
      setDeletingId("all");

      await API.delete("/research/tasks");

      setResearchTasks([]);
      setSelectedReport(null);

      alert("All research history deleted successfully.");
    } catch (error) {
      console.error("Failed to delete all research history:", error);
      alert("Unable to delete research history. Please try again.");
    } finally {
      setDeletingId(null);
    }
  };

  if (loading) {
    return <p>Loading research history...</p>;
  }

  if (error) {
    return <p>{error}</p>;
  }

  return (
    <div className="research-history">
      {/* Research History Header */}
      <div className="research-history-header">
        <div>
          <h2>Research History</h2>
          <p>View your previously created stock research tasks.</p>
        </div>

        {researchTasks.length > 0 && (
          <button
            className="delete-all-history-button"
            onClick={deleteAllResearchHistory}
            disabled={deletingId === "all"}
          >
            {deletingId === "all" ? "Deleting..." : "Delete All History"}
          </button>
        )}
      </div>

      {/* Research History Table */}
      {researchTasks.length === 0 ? (
        <p>No research history available yet.</p>
      ) : (
        <div className="research-table-container">
          <table className="research-table">
            <thead>
              <tr>
                <th>Company</th>
                <th>Ticker</th>
                <th>Market</th>
                <th>Period</th>
                <th>Date</th>
                <th>Status</th>
                <th>Report</th>
              </tr>
            </thead>

            <tbody>
              {researchTasks.map((task) => (
                <tr key={task.research_id}>
                  <td>{task.company_name}</td>
                  <td>{task.ticker}</td>
                  <td>{task.market}</td>
                  <td>{task.analysis_period}</td>
                  <td>{new Date(task.research_date).toLocaleDateString()}</td>

                  <td>
                    <span
                      className={`research-status ${(
                        task.status || ""
                      ).toLowerCase()}`}
                    >
                      {task.status}
                    </span>
                  </td>

                  <td>
                    <div className="research-action-buttons">
                      {task.status === "Completed" && task.report_content && (
                        <>
                          <button
                            className="view-report-button"
                            onClick={() => setSelectedReport(task)}
                          >
                            View Report
                          </button>

                          <button
                            className="download-report-button"
                            onClick={() => downloadResearchReport(task)}
                          >
                            Download PDF
                          </button>
                        </>
                      )}

                      <button
                        className="delete-report-button"
                        onClick={() => deleteResearchReport(task.research_id)}
                        disabled={deletingId === task.research_id}
                      >
                        {deletingId === task.research_id
                          ? "Deleting..."
                          : "Delete"}
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Research Report Modal */}
      {selectedReport && (
        <div
          className="report-modal-overlay"
          onClick={() => setSelectedReport(null)}
        >
          <div
            className="report-modal"
            onClick={(event) => event.stopPropagation()}
          >
            <button
              className="close-report-button"
              onClick={() => setSelectedReport(null)}
            >
              ×
            </button>

            {/* Report Header */}
            <div className="report-header">
              <span className="report-label">AI STOCK RESEARCH</span>

              <h2>{selectedReport.company_name}</h2>

              <p>
                {selectedReport.ticker} | {selectedReport.market}
              </p>

              <div className="report-meta">
                <span>Analysis Period: {selectedReport.analysis_period}</span>

                <span>
                  Generated:{" "}
                  {new Date(selectedReport.research_date).toLocaleDateString()}
                </span>
              </div>
            </div>

            {/* Structured Technical Analysis Dashboard */}
            {technicalAnalysisData && (
              <div className="report-content">
                <h3>Technical Indicators Dashboard</h3>

                <div className="report-metrics-grid">
                  {technicalMetrics.map((metric) => (
                    <div className="report-metric-card" key={metric.label}>
                      <span>{metric.label}</span>
                      <strong>{metric.value}</strong>
                    </div>
                  ))}
                </div>

                <h3>Technical Summary</h3>

                <div className="report-metrics-grid">
                  <div className="report-metric-card">
                    <span>Trend Classification</span>
                    <strong>{technicalAnalysisData.trend || "N/A"}</strong>
                  </div>

                  <div className="report-metric-card">
                    <span>Risk Level</span>
                    <strong>{technicalAnalysisData.risk_level || "N/A"}</strong>
                  </div>

                  <div className="report-metric-card">
                    <span>Analytical Signal</span>
                    <strong>{technicalAnalysisData.signal || "N/A"}</strong>
                  </div>

                  <div className="report-metric-card">
                    <span>Interpretation</span>
                    <strong>
                      {technicalAnalysisData.interpretation || "N/A"}
                    </strong>
                  </div>

                  <div className="report-metric-card">
                    <span>Bullish Conditions</span>
                    <strong>
                      {technicalAnalysisData.bullish_conditions ?? 0}
                    </strong>
                  </div>

                  <div className="report-metric-card">
                    <span>Bearish Conditions</span>
                    <strong>
                      {technicalAnalysisData.bearish_conditions ?? 0}
                    </strong>
                  </div>
                </div>

                <p>
                  Total Historical Records:{" "}
                  {technicalAnalysisData.total_records ?? "N/A"}
                </p>

                {/* Predefined Technical Conditions */}
                <h3>Technical Conditions</h3>

                {technicalConditions.length > 0 ? (
                  <div className="research-table-container">
                    <table className="research-table">
                      <thead>
                        <tr>
                          <th>Condition</th>
                          <th>Result</th>
                          <th>Interpretation</th>
                        </tr>
                      </thead>

                      <tbody>
                        {technicalConditions.map((condition, index) => {
                          const conditionName = getFirstValue(condition, [
                            "condition",
                            "name",
                            "description",
                            "label",
                          ]);

                          const conditionResult = getFirstValue(condition, [
                            "result",
                            "status",
                            "signal",
                            "classification",
                          ]);

                          const conditionInterpretation = getFirstValue(
                            condition,
                            [
                              "description",
                              "interpretation",
                              "explanation",
                              "meaning",
                            ],
                          );

                          return (
                            <tr key={index}>
                              <td>{formatConditionValue(conditionName)}</td>

                              <td>{formatConditionValue(conditionResult)}</td>

                              <td>
                                {formatConditionValue(conditionInterpretation)}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <p>No predefined technical conditions available.</p>
                )}
              </div>
            )}

            {/* Technical Charts */}
            {technicalAnalysisData && (
              <div className="report-content">
                <h3>Historical Price Trend</h3>

                {technicalChartData.length > 0 ? (
                  <div className="report-chart-container">
                    <ResponsiveContainer width="100%" height={350}>
                      <LineChart data={technicalChartData}>
                        <CartesianGrid strokeDasharray="3 3" />

                        <XAxis
                          dataKey="date"
                          tick={{ fontSize: 11 }}
                          minTickGap={30}
                        />

                        <YAxis
                          domain={["auto", "auto"]}
                          tick={{ fontSize: 11 }}
                        />

                        <Tooltip />
                        <Legend />

                        <Line
                          type="monotone"
                          dataKey="close"
                          name="Closing Price"
                          stroke="#2563eb"
                          dot={false}
                          connectNulls
                        />

                        <Line
                          type="monotone"
                          dataKey="sma_20"
                          name="SMA 20"
                          stroke="#16a34a"
                          dot={false}
                          connectNulls
                        />

                        <Line
                          type="monotone"
                          dataKey="sma_50"
                          name="SMA 50"
                          stroke="#dc2626"
                          dot={false}
                          connectNulls
                        />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                ) : (
                  <p>Historical chart data unavailable.</p>
                )}

                <h3>Exponential Moving Averages (EMA)</h3>

                {technicalChartData.length > 0 ? (
                  <div className="report-chart-container">
                    <ResponsiveContainer width="100%" height={300}>
                      <LineChart data={technicalChartData}>
                        <CartesianGrid strokeDasharray="3 3" />

                        <XAxis
                          dataKey="date"
                          tick={{ fontSize: 11 }}
                          minTickGap={30}
                        />

                        <YAxis
                          domain={["auto", "auto"]}
                          tick={{ fontSize: 11 }}
                        />

                        <Tooltip />
                        <Legend />

                        <Line
                          type="monotone"
                          dataKey="close"
                          name="Closing Price"
                          stroke="#2563eb"
                          dot={false}
                          connectNulls
                        />

                        <Line
                          type="monotone"
                          dataKey="ema_20"
                          name="EMA 20"
                          stroke="#9333ea"
                          dot={false}
                          connectNulls
                        />

                        <Line
                          type="monotone"
                          dataKey="ema_50"
                          name="EMA 50"
                          stroke="#ea580c"
                          dot={false}
                          connectNulls
                        />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                ) : (
                  <p>EMA chart data unavailable.</p>
                )}

                <h3>Relative Strength Index (RSI)</h3>

                {technicalChartData.some((item) => item.rsi !== null) ? (
                  <div className="report-chart-container">
                    <ResponsiveContainer width="100%" height={300}>
                      <LineChart data={technicalChartData}>
                        <CartesianGrid strokeDasharray="3 3" />

                        <XAxis
                          dataKey="date"
                          tick={{ fontSize: 11 }}
                          minTickGap={30}
                        />

                        <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} />

                        <Tooltip />
                        <Legend />

                        <ReferenceLine
                          y={70}
                          stroke="#dc2626"
                          strokeDasharray="5 5"
                          label="Overbought"
                        />

                        <ReferenceLine
                          y={30}
                          stroke="#16a34a"
                          strokeDasharray="5 5"
                          label="Oversold"
                        />

                        <Line
                          type="monotone"
                          dataKey="rsi"
                          name="RSI (14)"
                          stroke="#9333ea"
                          dot={false}
                          connectNulls
                        />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                ) : (
                  <p>RSI chart data unavailable.</p>
                )}

                <p>
                  RSI above 70 may indicate overbought conditions, while RSI
                  below 30 may indicate oversold conditions. These are
                  historical indicators, not guaranteed predictions.
                </p>

                <h3>Moving Average Convergence Divergence (MACD)</h3>

                {technicalChartData.some(
                  (item) => item.macd !== null || item.macd_signal !== null,
                ) ? (
                  <div className="report-chart-container">
                    <ResponsiveContainer width="100%" height={300}>
                      <LineChart data={technicalChartData}>
                        <CartesianGrid strokeDasharray="3 3" />

                        <XAxis
                          dataKey="date"
                          tick={{ fontSize: 11 }}
                          minTickGap={30}
                        />

                        <YAxis tick={{ fontSize: 11 }} />

                        <Tooltip />
                        <Legend />

                        <Line
                          type="monotone"
                          dataKey="macd"
                          name="MACD Line"
                          stroke="#2563eb"
                          dot={false}
                          connectNulls
                        />

                        <Line
                          type="monotone"
                          dataKey="macd_signal"
                          name="Signal Line"
                          stroke="#dc2626"
                          dot={false}
                          connectNulls
                        />

                        <Line
                          type="monotone"
                          dataKey="macd_histogram"
                          name="MACD Histogram"
                          stroke="#16a34a"
                          dot={false}
                          connectNulls
                        />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                ) : (
                  <p>MACD chart data unavailable.</p>
                )}

                <p>
                  MACD compares two moving averages to help identify momentum.
                  Crossovers and histogram changes provide insights into
                  historical market conditions, but do not guarantee future
                  price movements.
                </p>

                <p className="technical-disclaimer">
                  Technical indicators describe historical market conditions.
                  They should not be treated as guaranteed predictions of future
                  stock prices.
                </p>
              </div>
            )}

            {/* Legacy Technical Metric Cards */}
            {!technicalAnalysisData && technicalAnalysis && (
              <div className="report-content">
                <h3>Technical Analysis Metrics</h3>

                <div className="report-metrics-grid">
                  <div className="report-metric-card">
                    <span>Current Price</span>
                    <strong>{selectedMetrics.currentPrice}</strong>
                  </div>

                  <div className="report-metric-card">
                    <span>SMA 20 (Short-term)</span>
                    <strong>{selectedMetrics.sma20}</strong>
                  </div>

                  <div className="report-metric-card">
                    <span>SMA 50 (Medium-term)</span>
                    <strong>{selectedMetrics.sma50}</strong>
                  </div>

                  <div className="report-metric-card">
                    <span>Period Return</span>
                    <strong
                      className={
                        Number.parseFloat(selectedMetrics.periodReturn) >= 0
                          ? "metric-positive"
                          : "metric-negative"
                      }
                    >
                      {selectedMetrics.periodReturn}
                    </strong>
                  </div>

                  <div className="report-metric-card">
                    <span>Average Price</span>
                    <strong>{selectedMetrics.averagePrice}</strong>
                  </div>

                  <div className="report-metric-card">
                    <span>Highest Price</span>
                    <strong>{selectedMetrics.highestPrice}</strong>
                  </div>

                  <div className="report-metric-card">
                    <span>Lowest Price</span>
                    <strong>{selectedMetrics.lowestPrice}</strong>
                  </div>

                  <div className="report-metric-card">
                    <span>Volatility</span>
                    <strong>{selectedMetrics.volatility}</strong>
                  </div>

                  <div className="report-metric-card">
                    <span>Trend</span>
                    <strong>{selectedMetrics.trend}</strong>
                  </div>

                  <div className="report-metric-card">
                    <span>Risk Level</span>
                    <strong>{selectedMetrics.risk}</strong>
                  </div>
                </div>

                <div className="report-signal-section">
                  <span>Analytical Signal</span>
                  <strong className="report-signal-badge">
                    {selectedMetrics.signal}
                  </strong>
                </div>
              </div>
            )}

            {/* Professional Technical Analysis Report */}
            <div className="report-content professional-technical-report">
              <div className="technical-report-heading">
                <div>
                  <span className="technical-report-eyebrow">
                    MARKETMIND AI · TECHNICAL RESEARCH
                  </span>

                  <h3>Technical Analysis Report</h3>

                  <p>
                    Historical price performance, market momentum, and technical
                    indicator summary.
                  </p>
                </div>

                <span
                  className={`technical-trend-badge ${
                    selectedMetrics.trend.toLowerCase().includes("bullish")
                      ? "trend-bullish"
                      : selectedMetrics.trend.toLowerCase().includes("bearish")
                        ? "trend-bearish"
                        : "trend-neutral"
                  }`}
                >
                  {selectedMetrics.trend === "N/A"
                    ? "Trend Unavailable"
                    : selectedMetrics.trend}
                </span>
              </div>

              {technicalAnalysis ? (
                <>
                  {/* Main Summary */}
                  <div className="technical-report-summary">
                    <div className="technical-summary-price">
                      <span>Current Stock Price</span>

                      <strong>{selectedMetrics.currentPrice}</strong>

                      <span
                        className={`technical-return ${
                          Number.parseFloat(selectedMetrics.periodReturn) >= 0
                            ? "return-positive"
                            : "return-negative"
                        }`}
                      >
                        {selectedMetrics.periodReturn !== "N/A"
                          ? `${Number.parseFloat(selectedMetrics.periodReturn) >= 0 ? "+" : ""}${selectedMetrics.periodReturn}`
                          : "Return unavailable"}
                      </span>
                    </div>

                    <div className="technical-summary-signal">
                      <span>Analytical Signal</span>

                      <strong
                        className={`technical-signal-value ${
                          selectedMetrics.signal.toLowerCase().includes("buy")
                            ? "signal-buy"
                            : selectedMetrics.signal
                                  .toLowerCase()
                                  .includes("sell")
                              ? "signal-sell"
                              : "signal-neutral"
                        }`}
                      >
                        {selectedMetrics.signal}
                      </strong>

                      <span className="technical-risk-label">
                        Risk Level: <strong>{selectedMetrics.risk}</strong>
                      </span>
                    </div>
                  </div>

                  {/* Price Statistics */}
                  <div className="technical-report-section">
                    <h4>Price Performance</h4>

                    <div className="technical-report-grid">
                      <div className="technical-report-stat">
                        <span>Average Closing Price</span>
                        <strong>{selectedMetrics.averagePrice}</strong>
                      </div>

                      <div className="technical-report-stat">
                        <span>Highest Closing Price</span>
                        <strong>{selectedMetrics.highestPrice}</strong>
                      </div>

                      <div className="technical-report-stat">
                        <span>Lowest Closing Price</span>
                        <strong>{selectedMetrics.lowestPrice}</strong>
                      </div>

                      <div className="technical-report-stat">
                        <span>Average Volume</span>
                        <strong>{selectedMetrics.averageVolume}</strong>
                      </div>
                    </div>
                  </div>

                  {/* Moving Averages */}
                  <div className="technical-report-section">
                    <h4>Moving Average Indicators</h4>

                    <div className="technical-report-grid">
                      <div className="technical-report-stat">
                        <span>SMA 20</span>
                        <strong>{selectedMetrics.sma20}</strong>
                        <small>Short-term moving average</small>
                      </div>

                      <div className="technical-report-stat">
                        <span>SMA 50</span>
                        <strong>{selectedMetrics.sma50}</strong>
                        <small>Medium-term moving average</small>
                      </div>

                      <div className="technical-report-stat">
                        <span>EMA 20</span>
                        <strong>{selectedMetrics.ema20}</strong>
                        <small>Short-term exponential average</small>
                      </div>

                      <div className="technical-report-stat">
                        <span>EMA 50</span>
                        <strong>{selectedMetrics.ema50}</strong>
                        <small>Medium-term exponential average</small>
                      </div>
                    </div>
                  </div>

                  {/* Momentum Indicators */}
                  <div className="technical-report-section">
                    <h4>Momentum Indicators</h4>

                    <div className="technical-report-grid">
                      <div className="technical-report-stat">
                        <span>RSI (14)</span>
                        <strong>{selectedMetrics.rsi}</strong>
                        <small>Relative Strength Index</small>
                      </div>

                      <div className="technical-report-stat">
                        <span>MACD</span>
                        <strong>{selectedMetrics.macd}</strong>
                      </div>

                      <div className="technical-report-stat">
                        <span>MACD Signal</span>
                        <strong>{selectedMetrics.macdSignal}</strong>
                      </div>

                      <div className="technical-report-stat">
                        <span>MACD Histogram</span>
                        <strong>{selectedMetrics.macdHistogram}</strong>
                      </div>
                    </div>
                  </div>

                  {/* Risk and Interpretation */}
                  <div className="technical-report-section">
                    <h4>Risk and Market Interpretation</h4>

                    <div className="technical-report-grid">
                      <div className="technical-report-stat">
                        <span>Daily Volatility</span>
                        <strong>{selectedMetrics.volatility}</strong>
                      </div>

                      <div className="technical-report-stat">
                        <span>Risk Classification</span>
                        <strong>{selectedMetrics.risk}</strong>
                      </div>

                      <div className="technical-report-stat">
                        <span>Overall Interpretation</span>
                        <strong>{selectedMetrics.interpretation}</strong>
                      </div>

                      <div className="technical-report-stat">
                        <span>Historical Records</span>
                        <strong>{selectedMetrics.totalRecords}</strong>
                      </div>
                    </div>
                  </div>

                  {/* Technical Conditions Summary */}
                  <div className="technical-condition-summary">
                    <div>
                      <span className="condition-summary-label">
                        Bullish Conditions
                      </span>
                      <strong className="condition-bullish">
                        {selectedMetrics.bullishConditions}
                      </strong>
                    </div>

                    <div>
                      <span className="condition-summary-label">
                        Bearish Conditions
                      </span>
                      <strong className="condition-bearish">
                        {selectedMetrics.bearishConditions}
                      </strong>
                    </div>
                  </div>

                  {/* Disclaimer */}
                  <div className="technical-report-disclaimer">
                    <strong>Important Disclaimer</strong>

                    <p>
                      This report is generated using historical stock market
                      data and technical indicators. Technical indicators
                      describe past market conditions and do not guarantee
                      future price movements. This analysis should not be
                      treated as personalized investment advice.
                    </p>
                  </div>
                </>
              ) : (
                <p className="technical-report-unavailable">
                  Technical analysis report unavailable.
                </p>
              )}
            </div>

            {/* Professional Fundamental Analysis Report */}
            <div className="report-content professional-fundamental-report">
              <div className="fundamental-report-heading">
                <div>
                  <span className="fundamental-report-eyebrow">
                    MARKETMIND AI · FUNDAMENTAL RESEARCH
                  </span>

                  <h3>Fundamental Analysis Report</h3>

                  <p>
                    An overview of company financial performance, profitability,
                    financial stability, cash flow, and valuation.
                  </p>
                </div>

                <span className="fundamental-company-badge">
                  {fundamentalAnalysis?.company?.sector || "Financial Analysis"}
                </span>
              </div>

              {fundamentalAnalysis ? (
                <>
                  {/* Company Overview */}
                  <div className="fundamental-report-section">
                    <h4>Company Overview</h4>

                    <div className="fundamental-company-overview">
                      <div>
                        <span>Company</span>
                        <strong>
                          {fundamentalAnalysis.company?.company_name ||
                            selectedReport.company_name ||
                            "N/A"}
                        </strong>
                      </div>

                      <div>
                        <span>Ticker</span>
                        <strong>
                          {fundamentalAnalysis.company?.ticker ||
                            selectedReport.ticker ||
                            "N/A"}
                        </strong>
                      </div>

                      <div>
                        <span>Sector</span>
                        <strong>
                          {fundamentalAnalysis.company?.sector || "N/A"}
                        </strong>
                      </div>

                      <div>
                        <span>Industry</span>
                        <strong>
                          {fundamentalAnalysis.company?.industry || "N/A"}
                        </strong>
                      </div>
                    </div>
                  </div>

                  {/* Key Financial Highlights */}
                  <div className="fundamental-report-section">
                    <h4>Key Financial Highlights</h4>

                    <div className="fundamental-report-grid">
                      <div className="fundamental-stat-card">
                        <span>Revenue Growth</span>
                        <strong>
                          {formatPercentage(latestRevenue.revenue_growth)}
                        </strong>
                        <small>Latest available period</small>
                      </div>

                      <div className="fundamental-stat-card">
                        <span>Gross Profit Margin</span>
                        <strong>
                          {formatPercentage(
                            latestProfitability.gross_profit_margin,
                          )}
                        </strong>
                        <small>Revenue profitability</small>
                      </div>

                      <div className="fundamental-stat-card">
                        <span>Net Profit Margin</span>
                        <strong>
                          {formatPercentage(
                            latestProfitability.net_profit_margin,
                          )}
                        </strong>
                        <small>Net earnings efficiency</small>
                      </div>

                      <div className="fundamental-stat-card">
                        <span>EBITDA Margin</span>
                        <strong>
                          {formatPercentage(latestProfitability.ebitda_margin)}
                        </strong>
                        <small>Operating performance</small>
                      </div>

                      <div className="fundamental-stat-card">
                        <span>Debt-to-Equity</span>
                        <strong>
                          {formatNumber(latestStability.debt_to_equity_ratio)}
                        </strong>
                        <small>Financial leverage</small>
                      </div>

                      <div className="fundamental-stat-card">
                        <span>Current Ratio</span>
                        <strong>
                          {formatNumber(latestStability.current_ratio)}
                        </strong>
                        <small>Short-term liquidity</small>
                      </div>

                      <div className="fundamental-stat-card">
                        <span>P/E Ratio</span>
                        <strong>{formatNumber(valuation.pe_ratio)}</strong>
                        <small>Price-to-Earnings</small>
                      </div>

                      <div className="fundamental-stat-card">
                        <span>Return on Equity</span>
                        <strong>
                          {formatPercentage(valuation.roe_percentage)}
                        </strong>
                        <small>Shareholder return efficiency</small>
                      </div>
                    </div>
                  </div>

                  {/* Revenue Analysis */}
                  <div className="fundamental-report-section">
                    <h4>Revenue and Growth Analysis</h4>

                    {Array.isArray(fundamentalAnalysis.revenue_analysis) &&
                    fundamentalAnalysis.revenue_analysis.length > 0 ? (
                      <div className="research-table-container">
                        <table className="research-table fundamental-report-table">
                          <thead>
                            <tr>
                              <th>Year</th>
                              <th>Revenue</th>
                              <th>Revenue Growth</th>
                            </tr>
                          </thead>

                          <tbody>
                            {fundamentalAnalysis.revenue_analysis.map(
                              (item, index) => (
                                <tr key={item.year ?? index}>
                                  <td>{item.year ?? "N/A"}</td>
                                  <td>{formatNumber(item.revenue)}</td>
                                  <td>
                                    {formatPercentage(item.revenue_growth)}
                                  </td>
                                </tr>
                              ),
                            )}
                          </tbody>
                        </table>
                      </div>
                    ) : (
                      <p className="fundamental-empty-message">
                        Revenue history unavailable.
                      </p>
                    )}
                  </div>

                  {/* Profitability Analysis */}
                  <div className="fundamental-report-section">
                    <h4>Profitability Analysis</h4>

                    {Array.isArray(
                      fundamentalAnalysis.profitability_analysis,
                    ) &&
                    fundamentalAnalysis.profitability_analysis.length > 0 ? (
                      <div className="research-table-container">
                        <table className="research-table fundamental-report-table">
                          <thead>
                            <tr>
                              <th>Year</th>
                              <th>Gross Profit Margin</th>
                              <th>Net Profit Margin</th>
                              <th>EBITDA Margin</th>
                            </tr>
                          </thead>

                          <tbody>
                            {fundamentalAnalysis.profitability_analysis.map(
                              (item, index) => (
                                <tr key={item.year ?? index}>
                                  <td>{item.year ?? "N/A"}</td>
                                  <td>
                                    {formatPercentage(item.gross_profit_margin)}
                                  </td>
                                  <td>
                                    {formatPercentage(item.net_profit_margin)}
                                  </td>
                                  <td>
                                    {formatPercentage(item.ebitda_margin)}
                                  </td>
                                </tr>
                              ),
                            )}
                          </tbody>
                        </table>
                      </div>
                    ) : (
                      <p className="fundamental-empty-message">
                        Profitability history unavailable.
                      </p>
                    )}
                  </div>

                  {/* Financial Stability */}
                  <div className="fundamental-report-section">
                    <h4>Financial Stability</h4>

                    {Array.isArray(fundamentalAnalysis.financial_stability) &&
                    fundamentalAnalysis.financial_stability.length > 0 ? (
                      <div className="research-table-container">
                        <table className="research-table fundamental-report-table">
                          <thead>
                            <tr>
                              <th>Year</th>
                              <th>Total Debt</th>
                              <th>Total Assets</th>
                              <th>Shareholders' Equity</th>
                              <th>Debt-to-Equity</th>
                              <th>Current Ratio</th>
                            </tr>
                          </thead>

                          <tbody>
                            {fundamentalAnalysis.financial_stability.map(
                              (item, index) => (
                                <tr key={item.year ?? index}>
                                  <td>{item.year ?? "N/A"}</td>
                                  <td>{formatNumber(item.total_debt)}</td>
                                  <td>{formatNumber(item.total_assets)}</td>
                                  <td>
                                    {formatNumber(item.stockholders_equity)}
                                  </td>
                                  <td>
                                    {formatNumber(item.debt_to_equity_ratio)}
                                  </td>
                                  <td>{formatNumber(item.current_ratio)}</td>
                                </tr>
                              ),
                            )}
                          </tbody>
                        </table>
                      </div>
                    ) : (
                      <p className="fundamental-empty-message">
                        Financial stability data unavailable.
                      </p>
                    )}
                  </div>

                  {/* Cash Flow Analysis */}
                  <div className="fundamental-report-section">
                    <h4>Cash Flow Analysis</h4>

                    {Array.isArray(fundamentalAnalysis.cash_flow_analysis) &&
                    fundamentalAnalysis.cash_flow_analysis.length > 0 ? (
                      <div className="research-table-container">
                        <table className="research-table fundamental-report-table">
                          <thead>
                            <tr>
                              <th>Year</th>
                              <th>Operating Cash Flow</th>
                              <th>Investing Cash Flow</th>
                              <th>Financing Cash Flow</th>
                              <th>Free Cash Flow</th>
                            </tr>
                          </thead>

                          <tbody>
                            {fundamentalAnalysis.cash_flow_analysis.map(
                              (item, index) => (
                                <tr key={item.year ?? index}>
                                  <td>{item.year ?? "N/A"}</td>
                                  <td>
                                    {formatNumber(item.operating_cash_flow)}
                                  </td>
                                  <td>
                                    {formatNumber(item.investing_cash_flow)}
                                  </td>
                                  <td>
                                    {formatNumber(item.financing_cash_flow)}
                                  </td>
                                  <td>{formatNumber(item.free_cash_flow)}</td>
                                </tr>
                              ),
                            )}
                          </tbody>
                        </table>
                      </div>
                    ) : (
                      <p className="fundamental-empty-message">
                        Cash flow history unavailable.
                      </p>
                    )}

                    <div className="fundamental-cash-flow-highlight">
                      <span>Latest Operating Cash Flow</span>
                      <strong>
                        {formatNumber(latestCashFlow.operating_cash_flow)}
                      </strong>

                      <span>Latest Free Cash Flow</span>
                      <strong>
                        {formatNumber(latestCashFlow.free_cash_flow)}
                      </strong>
                    </div>
                  </div>

                  {/* Valuation Analysis */}
                  <div className="fundamental-report-section">
                    <h4>Valuation Analysis</h4>

                    <div className="fundamental-report-grid">
                      <div className="fundamental-stat-card">
                        <span>Price-to-Earnings (P/E)</span>
                        <strong>{formatNumber(valuation.pe_ratio)}</strong>
                        <small>Market price relative to earnings</small>
                      </div>

                      <div className="fundamental-stat-card">
                        <span>Price-to-Book (P/B)</span>
                        <strong>{formatNumber(valuation.pb_ratio)}</strong>
                        <small>Market price relative to book value</small>
                      </div>

                      <div className="fundamental-stat-card">
                        <span>Return on Equity (ROE)</span>
                        <strong>
                          {formatPercentage(valuation.roe_percentage)}
                        </strong>
                        <small>Return generated on shareholders' equity</small>
                      </div>
                    </div>
                  </div>

                  {/* Historical Performance */}
                  <div className="fundamental-report-section">
                    <h4>Historical Performance</h4>

                    <div className="fundamental-report-grid">
                      <div className="fundamental-stat-card">
                        <span>Revenue Trend</span>
                        <strong>
                          {historicalPerformance.revenue_trend || "N/A"}
                        </strong>
                      </div>

                      <div className="fundamental-stat-card">
                        <span>Net Income Trend</span>
                        <strong>
                          {historicalPerformance.net_income_trend || "N/A"}
                        </strong>
                      </div>

                      <div className="fundamental-stat-card">
                        <span>Profitability Trend</span>
                        <strong>
                          {historicalPerformance.profitability_trend || "N/A"}
                        </strong>
                      </div>
                    </div>

                    <div className="fundamental-period-label">
                      <span>Analysis Period</span>

                      <strong>
                        {historicalPerformance.period_analyzed?.start_year ||
                          "N/A"}
                        {" – "}
                        {historicalPerformance.period_analyzed?.end_year ||
                          "N/A"}
                      </strong>
                    </div>
                  </div>

                  {/* Financial Interpretation */}
                  <div className="fundamental-report-section">
                    <h4>Financial Interpretation</h4>

                    <div className="fundamental-interpretation-grid">
                      <div className="fundamental-interpretation-card">
                        <h5>Revenue</h5>
                        <p>
                          {fundamentalInterpretation.revenue ||
                            "No interpretation available."}
                        </p>
                      </div>

                      <div className="fundamental-interpretation-card">
                        <h5>Profitability</h5>

                        {Array.isArray(
                          fundamentalInterpretation.profitability,
                        ) &&
                        fundamentalInterpretation.profitability.length > 0 ? (
                          <ul>
                            {fundamentalInterpretation.profitability.map(
                              (item, index) => (
                                <li key={index}>{item}</li>
                              ),
                            )}
                          </ul>
                        ) : (
                          <p>No profitability interpretation available.</p>
                        )}
                      </div>

                      <div className="fundamental-interpretation-card">
                        <h5>Financial Stability</h5>

                        {Array.isArray(
                          fundamentalInterpretation.financial_stability,
                        ) &&
                        fundamentalInterpretation.financial_stability.length >
                          0 ? (
                          <ul>
                            {fundamentalInterpretation.financial_stability.map(
                              (item, index) => (
                                <li key={index}>{item}</li>
                              ),
                            )}
                          </ul>
                        ) : (
                          <p>
                            No financial stability interpretation available.
                          </p>
                        )}
                      </div>

                      <div className="fundamental-interpretation-card">
                        <h5>Cash Flow</h5>

                        {Array.isArray(fundamentalInterpretation.cash_flow) &&
                        fundamentalInterpretation.cash_flow.length > 0 ? (
                          <ul>
                            {fundamentalInterpretation.cash_flow.map(
                              (item, index) => (
                                <li key={index}>{item}</li>
                              ),
                            )}
                          </ul>
                        ) : (
                          <p>No cash flow interpretation available.</p>
                        )}
                      </div>

                      <div className="fundamental-interpretation-card">
                        <h5>Valuation</h5>

                        {Array.isArray(fundamentalInterpretation.valuation) &&
                        fundamentalInterpretation.valuation.length > 0 ? (
                          <ul>
                            {fundamentalInterpretation.valuation.map(
                              (item, index) => (
                                <li key={index}>{item}</li>
                              ),
                            )}
                          </ul>
                        ) : (
                          <p>No valuation interpretation available.</p>
                        )}
                      </div>
                    </div>
                  </div>

                  {/* Data Quality */}
                  <div className="fundamental-report-section">
                    <h4>Data Quality Assessment</h4>

                    {fundamentalAnalysis.data_quality &&
                    Object.keys(fundamentalAnalysis.data_quality).length > 0 ? (
                      <div className="fundamental-data-quality">
                        {Object.entries(fundamentalAnalysis.data_quality).map(
                          ([key, value]) => (
                            <div className="fundamental-quality-item" key={key}>
                              <h5>
                                {key
                                  .replaceAll("_", " ")
                                  .replace(/\b\w/g, (letter) =>
                                    letter.toUpperCase(),
                                  )}
                              </h5>

                              {value !== null &&
                              typeof value === "object" &&
                              !Array.isArray(value) ? (
                                <div className="fundamental-quality-details">
                                  {Object.entries(value).map(
                                    ([detailKey, detailValue]) => (
                                      <p key={detailKey}>
                                        <strong>
                                          {detailKey.replaceAll("_", " ")}:
                                        </strong>{" "}
                                        {detailValue !== null &&
                                        typeof detailValue === "object"
                                          ? JSON.stringify(detailValue)
                                          : String(detailValue ?? "N/A")}
                                      </p>
                                    ),
                                  )}
                                </div>
                              ) : (
                                <p>{String(value ?? "N/A")}</p>
                              )}
                            </div>
                          ),
                        )}
                      </div>
                    ) : (
                      <p className="fundamental-empty-message">
                        Data quality information unavailable.
                      </p>
                    )}
                  </div>

                  {/* Disclaimer */}
                  <div className="fundamental-report-disclaimer">
                    <strong>Important Disclaimer</strong>

                    <p>
                      This report is based on available historical financial
                      statements and market data. Financial ratios and
                      historical performance provide insights into a company's
                      financial condition but do not guarantee future
                      performance. Data availability, accounting practices, and
                      industry differences may affect comparisons. This report
                      is for informational and research purposes and should not
                      be treated as personalized investment advice.
                    </p>
                  </div>
                </>
              ) : (
                <p className="fundamental-empty-message">
                  Fundamental analysis unavailable.
                </p>
              )}
            </div>

            {/* Peer Comparison */}
            <div className="report-content">
              <h3>Peer Comparison</h3>

              {peerComparison?.peer_comparison_available ? (
                <>
                  <p>
                    Comparing{" "}
                    {peerComparison.company?.company_name ||
                      peerComparison.company?.ticker}{" "}
                    with its industry peers.
                  </p>

                  <div className="research-table-container">
                    <table className="research-table">
                      <thead>
                        <tr>
                          <th>Financial Metric</th>

                          <th>{peerComparison.company?.ticker}</th>

                          {peerComparison.peers?.map((peer) => (
                            <th key={peer.ticker}>{peer.ticker}</th>
                          ))}
                        </tr>
                      </thead>

                      <tbody>
                        {[
                          {
                            label: "Revenue Growth",
                            key: "revenue_growth",
                            suffix: "%",
                          },
                          {
                            label: "Gross Profit Margin",
                            key: "gross_profit_margin",
                            suffix: "%",
                          },
                          {
                            label: "Net Profit Margin",
                            key: "net_profit_margin",
                            suffix: "%",
                          },
                          {
                            label: "EBITDA Margin",
                            key: "ebitda_margin",
                            suffix: "%",
                          },
                          {
                            label: "Debt-to-Equity",
                            key: "debt_to_equity_ratio",
                            suffix: "",
                          },
                          {
                            label: "Current Ratio",
                            key: "current_ratio",
                            suffix: "",
                          },
                          {
                            label: "P/E Ratio",
                            key: "pe_ratio",
                            suffix: "",
                          },
                          {
                            label: "P/B Ratio",
                            key: "pb_ratio",
                            suffix: "",
                          },
                          {
                            label: "ROE",
                            key: "roe_percentage",
                            suffix: "%",
                          },
                        ].map((metric) => (
                          <tr key={metric.key}>
                            <td>{metric.label}</td>

                            <td>
                              {peerComparison.company?.metrics?.[metric.key] !=
                              null
                                ? `${formatNumber(
                                    peerComparison.company.metrics[metric.key],
                                  )}${metric.suffix}`
                                : "N/A"}
                            </td>

                            {peerComparison.peers?.map((peer) => (
                              <td key={peer.ticker}>
                                {peer.metrics?.[metric.key] != null
                                  ? `${formatNumber(
                                      peer.metrics[metric.key],
                                    )}${metric.suffix}`
                                  : "N/A"}
                              </td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </>
              ) : (
                <p>
                  {peerComparison?.message ||
                    "Peer comparison is currently unavailable."}
                </p>
              )}
            </div>

            {/* News and Sentiment Analysis */}
            <NewsSentimentAnalysis data={newsSentimentAnalysis} />
            {/* Report Footer */}
            <div className="report-footer">
              <p>
                Generated using historical stock data and rule-based financial
                analysis.
              </p>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default ResearchHistory;
