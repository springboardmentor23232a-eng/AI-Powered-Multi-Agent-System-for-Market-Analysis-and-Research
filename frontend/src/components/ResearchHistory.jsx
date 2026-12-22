import { useCallback, useEffect, useState } from "react";
import API from "../services/api";
import jsPDF from "jspdf";
import NewsSentimentAnalysis from "./NewsSentimentAnalysis";
import SupervisorExecution from "./SupervisorExecution";
import DrawdownProfitLossChart from "./DrawdownProfitLossChart";
import "./ResearchHistory.css";
import {
  ResponsiveContainer,
  LineChart,
  Line,
  BarChart,
  Bar,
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
  const source = Array.isArray(chartData)
    ? chartData
    : Array.isArray(chartData?.chart_data)
      ? chartData.chart_data
      : [];

  return source.map((item) => ({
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

// Normalize the prediction agent's historical price, volatility, and forecast arrays.
function normalizePredictionSeries(data, fields) {
  if (!Array.isArray(data)) return [];

  return data
    .map((item) => {
      const normalized = {
        date: item?.date || item?.datetime || "",
      };

      fields.forEach((field) => {
        normalized[field] = chartNumber(item?.[field]);
      });

      if (item?.session !== undefined) {
        normalized.session = chartNumber(item.session);
      }

      return normalized;
    })
    .filter((item) => item.date);
}

// Generate a clearly labelled illustrative volatility projection.
// These are interpolated values, NOT individual ML predictions.
function createIllustrativeVolatilityProjection(
  historicalData,
  forecastValue,
  horizon = 20,
) {
  if (
    !Array.isArray(historicalData) ||
    historicalData.length === 0 ||
    !Number.isFinite(Number(forecastValue))
  ) {
    return [];
  }

  const validHistorical = historicalData.filter((item) =>
    Number.isFinite(Number(item.volatility_20)),
  );

  if (validHistorical.length === 0) return [];

  const latestHistorical = Number(
    validHistorical[validHistorical.length - 1].volatility_20,
  );

  const forecast = Number(forecastValue);

  const chartData = validHistorical.map((item, index) => ({
    date: item.date,
    historical_volatility: Number(item.volatility_20),
    projected_volatility:
      index === validHistorical.length - 1 ? latestHistorical : null,
  }));

  for (let session = 1; session <= horizon; session++) {
    const projectedValue =
      latestHistorical + ((forecast - latestHistorical) * session) / horizon;

    chartData.push({
      date: `T+${session}`,
      historical_volatility: null,
      projected_volatility: Number(projectedValue.toFixed(3)),
      forecast_session: session,
    });
  }

  return chartData;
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

function formatRiskLabel(value) {
  return String(value || "")
    .replaceAll("_", " ")
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function formatRiskValue(value) {
  if (value === null || value === undefined || value === "") {
    return "N/A";
  }

  if (typeof value === "boolean") {
    return value ? "Yes" : "No";
  }

  if (typeof value === "number") {
    return formatNumber(value);
  }

  if (typeof value === "string") {
    return value;
  }

  return null;
}

function getRiskSeverity(item) {
  if (!item || typeof item !== "object") return "unknown";

  const severity = [
    item.severity,
    item.risk_level,
    item.risk,
    item.priority,
  ].find((value) => typeof value === "string");

  return severity ? severity.toLowerCase() : "unknown";
}

// Find a Low / Medium / High score object inside an ML component.
function findRiskClassScores(value, depth = 0) {
  if (!value || typeof value !== "object" || depth > 5) {
    return null;
  }

  if (!Array.isArray(value)) {
    const normalized = Object.fromEntries(
      Object.entries(value).map(([key, item]) => [
        key.toLowerCase().replaceAll("_", " "),
        item,
      ]),
    );

    const low = normalized.low;
    const medium = normalized.medium;
    const high = normalized.high;

    if (
      [low, medium, high].some(
        (score) => typeof score === "number" && Number.isFinite(score),
      )
    ) {
      return {
        source: value,
        scores: { Low: low, Medium: medium, High: high },
      };
    }
  }

  for (const item of Object.values(value)) {
    const result = findRiskClassScores(item, depth + 1);
    if (result) return result;
  }

  return null;
}

// Render nested risk data without exposing raw JSON.
function RiskStructuredData({ data, depth = 0 }) {
  if (data === null || data === undefined) {
    return <span>N/A</span>;
  }

  if (Array.isArray(data)) {
    if (data.length === 0) {
      return <p>No records available.</p>;
    }

    return (
      <div className="risk-structured-list">
        {data.map((item, index) => (
          <div className="risk-detail-card" key={index}>
            {item && typeof item === "object" ? (
              <RiskStructuredData data={item} depth={depth + 1} />
            ) : (
              <p>{formatRiskValue(item)}</p>
            )}
          </div>
        ))}
      </div>
    );
  }

  if (typeof data !== "object") {
    return <span>{formatRiskValue(data)}</span>;
  }

  const entries = Object.entries(data).filter(
    ([key]) => !["status", "message", "error"].includes(key.toLowerCase()),
  );

  if (entries.length === 0) {
    return <span>No additional details available.</span>;
  }

  return (
    <div className="risk-structured-content">
      {entries.map(([key, value]) => {
        const label = formatRiskLabel(key);
        const severity = getRiskSeverity(
          key === "severity" || key === "risk_level"
            ? { severity: value }
            : null,
        );

        if (Array.isArray(value)) {
          return (
            <div className="risk-nested-section" key={key}>
              <h5>{label}</h5>
              <RiskStructuredData data={value} depth={depth + 1} />
            </div>
          );
        }

        if (value && typeof value === "object") {
          return (
            <div className="risk-nested-section" key={key}>
              <h5>{label}</h5>
              <RiskStructuredData data={value} depth={depth + 1} />
            </div>
          );
        }

        return (
          <div className="risk-detail-row" key={key}>
            <span>{label}</span>
            <strong
              className={
                ["low", "medium", "high", "critical"].includes(severity)
                  ? `risk-severity-text ${severity}`
                  : ""
              }
            >
              {formatRiskValue(value)}
            </strong>
          </div>
        );
      })}
    </div>
  );
}

// Display ML class scores as comparative bars.
// These are model scores, NOT calibrated probabilities.
function RiskScoreVisualization({ component }) {
  const result = findRiskClassScores(component);

  if (!result) return null;

  const entries = Object.entries(result.scores).filter(
    ([, value]) => typeof value === "number" && Number.isFinite(value),
  );

  if (entries.length === 0) return null;

  const maximum = Math.max(...entries.map(([, value]) => value), 0);

  return (
    <div className="risk-score-visualization">
      <h5>ML Risk Classification Scores</h5>

      {entries.map(([label, value]) => {
        const width =
          maximum > 0 ? Math.max(0, Math.min(100, (value / maximum) * 100)) : 0;

        return (
          <div className="risk-score-row" key={label}>
            <div className="risk-score-label">
              <span>{label} Risk</span>
              <strong>{formatNumber(value)}</strong>
            </div>

            <div className="risk-score-track">
              <div
                className={`risk-score-fill ${label.toLowerCase()}`}
                style={{ width: `${width}%` }}
              />
            </div>
          </div>
        );
      })}

      <p className="risk-score-note">
        These bars compare the model's class scores. They are not calibrated
        probabilities or guarantees of future risk.
      </p>
    </div>
  );
}

function ResearchHistory() {
  const [researchTasks, setResearchTasks] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [selectedReport, setSelectedReport] = useState(null);
  const [deletingId, setDeletingId] = useState(null);
  const [activeExecution, setActiveExecution] = useState(null);
  const [executionStatus, setExecutionStatus] = useState(null);
  const [executionError, setExecutionError] = useState("");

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

  // Listen for research started from StockSearch or Watchlist
  useEffect(() => {
    const handleSupervisorResearchStarted = (event) => {
      const researchId = event.detail?.researchId;

      if (!researchId) return;

      setActiveExecution({ researchId });
      setExecutionStatus(null);
      setExecutionError("");

      fetchResearchHistory(false);
    };

    window.addEventListener(
      "supervisorResearchStarted",
      handleSupervisorResearchStarted,
    );

    return () => {
      window.removeEventListener(
        "supervisorResearchStarted",
        handleSupervisorResearchStarted,
      );
    };
  }, [fetchResearchHistory]);

  // Poll live specialist-agent execution status
  useEffect(() => {
    const researchId = activeExecution?.researchId;

    if (!researchId) return;

    const researchStatus = String(
      executionStatus?.research_status || "",
    ).toLowerCase();

    if (["completed", "failed", "cancelled"].includes(researchStatus)) {
      return;
    }

    let isMounted = true;

    const fetchExecutionStatus = async () => {
      try {
        const response = await API.get(
          `/research/tasks/${researchId}/execution-status`,
        );

        if (!isMounted) return;

        setExecutionStatus(response.data);
        setExecutionError("");

        fetchResearchHistory(false);
      } catch (err) {
        if (!isMounted) return;

        console.error("Execution status error:", err);
        setExecutionError("Unable to refresh live agent execution status.");
      }
    };

    fetchExecutionStatus();

    const pollingInterval = setInterval(fetchExecutionStatus, 4000);

    return () => {
      isMounted = false;
      clearInterval(pollingInterval);
    };
  }, [
    activeExecution?.researchId,
    executionStatus?.research_status,
    fetchResearchHistory,
  ]);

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
  const technicalChartData = normalizeTechnicalChartData(technicalAnalysisData);

  // The technical-analysis payload may be either a summary object or a raw time-series array.
  const latestTechnicalPoint = Array.isArray(technicalAnalysisData)
    ? technicalAnalysisData[technicalAnalysisData.length - 1] || {}
    : {};

  const technicalSummaryData = Array.isArray(technicalAnalysisData)
    ? {
        ...latestTechnicalPoint,
        current_price: latestTechnicalPoint.close,
        sma_20: latestTechnicalPoint.sma_20,
        sma_50: latestTechnicalPoint.sma_50,
        ema_20: latestTechnicalPoint.ema_20,
        ema_50: latestTechnicalPoint.ema_50,
        rsi_14: latestTechnicalPoint.rsi_14,
        macd: latestTechnicalPoint.macd,
        macd_signal: latestTechnicalPoint.macd_signal,
        macd_histogram: latestTechnicalPoint.macd_histogram,
        total_records: technicalAnalysisData.length,
      }
    : technicalAnalysisData || {};

  // Technical conditions are available when the backend provides a summary object.
  const technicalConditions = Array.isArray(
    technicalSummaryData?.technical_conditions,
  )
    ? technicalSummaryData.technical_conditions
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
  // Risk Analysis Agent data
  const riskAnalysis = selectedReportData?.risk_analysis || null;
  // Experimental ML Volatility Forecast data
  const volatilityForecast = selectedReportData?.volatility_forecast || null;
  // One-Year Drawdown and Profit/Loss Analysis
  const drawdownProfitLossAnalysis =
    selectedReportData?.drawdown_profit_loss_analysis || null;

  const drawdownMetrics = drawdownProfitLossAnalysis?.analysis || {};

  const drawdownChartData = Array.isArray(
    drawdownProfitLossAnalysis?.chart?.chart_data,
  )
    ? drawdownProfitLossAnalysis.chart.chart_data
    : [];

  const riskAnalyses = riskAnalysis?.analyses || {};
  const alternativeScenarios = riskAnalyses?.alternative_scenarios || null;

  const riskSummary = riskAnalysis?.summary || {};

  // Prediction agent data: these are actual backend arrays, not generated in the UI.
  const predictionAnalysis = selectedReportData?.prediction_analysis || null;

  const historicalPriceData = normalizePredictionSeries(
    predictionAnalysis?.historical_chart_data,
    ["actual_price"],
  );

  const historicalVolatilityData = normalizePredictionSeries(
    predictionAnalysis?.historical_volatility_data,
    ["volatility_20", "volatility_60"],
  );
  // Experimental 20-session illustrative volatility projection
  const illustrativeVolatilityData = createIllustrativeVolatilityProjection(
    historicalVolatilityData,
    volatilityForecast?.predicted_annualized_volatility_percent,
    20,
  );

  const futurePredictionData = normalizePredictionSeries(
    predictionAnalysis?.future_predictions,
    ["predicted_price", "predicted_return_percentage"],
  );

  const selectedMetrics = extractTechnicalMetrics(technicalAnalysis);

  // Structured technical indicator cards
  const technicalMetrics = technicalAnalysisData
    ? [
        {
          label: "Current Price",
          value: formatNumber(technicalSummaryData.current_price),
        },
        {
          label: "SMA 20",
          value: formatNumber(technicalSummaryData.sma_20),
        },
        {
          label: "SMA 50",
          value: formatNumber(technicalSummaryData.sma_50),
        },
        {
          label: "EMA 20",
          value: formatNumber(technicalSummaryData.ema_20),
        },
        {
          label: "EMA 50",
          value: formatNumber(technicalSummaryData.ema_50),
        },
        {
          label: "RSI (14)",
          value: formatNumber(technicalSummaryData.rsi_14),
        },
        {
          label: "MACD",
          value: formatNumber(technicalSummaryData.macd),
        },
        {
          label: "MACD Signal",
          value: formatNumber(technicalSummaryData.macd_signal),
        },
        {
          label: "MACD Histogram",
          value: formatNumber(technicalSummaryData.macd_histogram),
        },
        {
          label: "Daily Volatility",
          value: formatPercentage(technicalSummaryData.volatility),
        },
      ]
    : [];

  // Download research report as PDF

  // Download a professionally structured research report as PDF
  const downloadResearchReport = (task) => {
    const doc = new jsPDF();

    const pageWidth = doc.internal.pageSize.getWidth();
    const pageHeight = doc.internal.pageSize.getHeight();

    const margin = 16;
    const contentWidth = pageWidth - margin * 2;

    const reportData = parseReportContent(task.report_content) || {};

    const generatedAt = new Intl.DateTimeFormat("en-IN", {
      dateStyle: "long",
      timeStyle: "medium",
      timeZone: "Asia/Kolkata",
    }).format(new Date());

    const companyName =
      task.company_name ||
      reportData.fundamental_analysis?.company?.company_name ||
      reportData.prediction_analysis?.company_name ||
      task.ticker ||
      "Company";

    const ticker = task.ticker || "N/A";
    const market = task.market || "N/A";
    const analysisPeriod = task.analysis_period || "N/A";

    const technicalData = reportData.technical_analysis_data;
    const technicalSeries = normalizeTechnicalChartData(technicalData);

    const technicalSummary = Array.isArray(technicalData)
      ? technicalData[technicalData.length - 1] || {}
      : technicalData || {};

    const legacyTechnical = extractTechnicalMetrics(
      reportData.technical_analysis,
    );

    const fundamental = reportData.fundamental_analysis || {};
    const revenue = Array.isArray(fundamental.revenue_analysis)
      ? fundamental.revenue_analysis.slice(-1)[0] || {}
      : {};

    const profitability = Array.isArray(fundamental.profitability_analysis)
      ? fundamental.profitability_analysis.slice(-1)[0] || {}
      : {};

    const stability = Array.isArray(fundamental.financial_stability)
      ? fundamental.financial_stability.slice(-1)[0] || {}
      : {};

    const cashFlow = Array.isArray(fundamental.cash_flow_analysis)
      ? fundamental.cash_flow_analysis.slice(-1)[0] || {}
      : {};

    const valuation = fundamental.valuation_analysis || {};
    const historicalPerformance = fundamental.historical_performance || {};
    const fundamentalInterpretation = fundamental.interpretation || {};

    const peer = reportData.peer_comparison || {};
    const news = reportData.news_sentiment_analysis || {};
    const risk = reportData.risk_analysis || {};
    const riskSummary = risk.summary || {};
    const riskAnalyses = risk.analyses || {};
    const prediction = reportData.prediction_analysis || {};

    const historicalPrices = normalizePredictionSeries(
      prediction.historical_chart_data,
      ["actual_price"],
    );

    const forecastPrices = normalizePredictionSeries(
      prediction.future_predictions,
      ["predicted_price"],
    );

    const execution =
      reportData.agent_execution || reportData.supervisor_execution || {};

    let y = 0;

    const colors = {
      black: [17, 20, 26],
      gold: [216, 180, 90],
      darkGold: [161, 126, 49],
      text: [48, 54, 64],
      muted: [112, 119, 129],
      light: [245, 246, 248],
      border: [222, 225, 230],
      white: [255, 255, 255],
      green: [39, 130, 91],
      red: [183, 67, 67],
    };

    const safeText = (value) => {
      if (value === null || value === undefined || value === "") {
        return "N/A";
      }

      if (typeof value === "object") {
        return "Available";
      }

      return String(value);
    };

    const displayNumber = (value) => {
      if (value === null || value === undefined || value === "") {
        return "N/A";
      }

      const number = Number(value);

      return Number.isFinite(number)
        ? number.toLocaleString("en-IN", {
            maximumFractionDigits: 2,
          })
        : safeText(value);
    };

    const displayPercent = (value) => {
      if (value === null || value === undefined || value === "") {
        return "N/A";
      }

      return `${displayNumber(value)}%`;
    };

    const firstAvailable = (object, keys) => {
      for (const key of keys) {
        if (
          object &&
          object[key] !== undefined &&
          object[key] !== null &&
          object[key] !== ""
        ) {
          return object[key];
        }
      }

      return null;
    };

    const addPage = () => {
      doc.addPage();
      y = 22;
      addPageHeader();
    };

    const addPageHeader = () => {
      doc.setFillColor(...colors.black);
      doc.rect(0, 0, pageWidth, 13, "F");

      doc.setFont("helvetica", "bold");
      doc.setFontSize(8);
      doc.setTextColor(...colors.gold);
      doc.text("MARKETMIND AI", margin, 8.5);

      doc.setFont("helvetica", "normal");
      doc.setTextColor(...colors.white);
      doc.text("STOCK RESEARCH REPORT", pageWidth - margin, 8.5, {
        align: "right",
      });
    };

    const ensureSpace = (requiredHeight) => {
      if (y + requiredHeight > pageHeight - 19) {
        addPage();
      }
    };

    const addText = (value, options = {}) => {
      const {
        size = 9,
        bold = false,
        color = colors.text,
        x = margin,
        width = contentWidth,
        lineGap = 1.8,
      } = options;

      const text = safeText(value);

      doc.setFont("helvetica", bold ? "bold" : "normal");
      doc.setFontSize(size);
      doc.setTextColor(...color);

      const lines = doc.splitTextToSize(text, width);
      const lineHeight = size * 0.42 + lineGap;

      ensureSpace(lines.length * lineHeight + 1);

      doc.text(lines, x, y);
      y += lines.length * lineHeight;

      return lines.length * lineHeight;
    };

    const addSection = (title, subtitle = "") => {
      ensureSpace(19);

      y += 5;

      doc.setFillColor(...colors.gold);
      doc.rect(margin, y - 3, 2, 10, "F");

      doc.setFont("helvetica", "bold");
      doc.setFontSize(14);
      doc.setTextColor(...colors.black);
      doc.text(title, margin + 6, y + 4);

      y += 12;

      if (subtitle) {
        addText(subtitle, {
          size: 8,
          color: colors.muted,
        });
        y += 2;
      }
    };

    const addParagraph = (value) => {
      if (
        value === null ||
        value === undefined ||
        value === "" ||
        typeof value === "object"
      ) {
        return;
      }

      addText(value, {
        size: 8.5,
        color: colors.text,
        lineGap: 2,
      });

      y += 2;
    };

    const addMetricTable = (title, rows) => {
      const validRows = rows.filter(
        (row) =>
          row &&
          row.label &&
          row.value !== null &&
          row.value !== undefined &&
          row.value !== "",
      );

      if (validRows.length === 0) return;

      ensureSpace(15);

      if (title) {
        addText(title, {
          size: 10,
          bold: true,
          color: colors.black,
        });

        y += 3;
      }

      const rowHeight = 8;

      validRows.forEach((row, index) => {
        ensureSpace(rowHeight + 1);

        if (index % 2 === 0) {
          doc.setFillColor(...colors.light);
          doc.rect(margin, y - 5, contentWidth, rowHeight, "F");
        }

        doc.setFont("helvetica", "normal");
        doc.setFontSize(8);
        doc.setTextColor(...colors.muted);
        doc.text(String(row.label), margin + 3, y);

        doc.setFont("helvetica", "bold");
        doc.setTextColor(...colors.text);

        const value = safeText(row.value);
        const wrapped = doc.splitTextToSize(value, contentWidth * 0.48);

        doc.text(wrapped[0] || "N/A", pageWidth - margin - 3, y, {
          align: "right",
        });

        y += rowHeight;
      });

      y += 3;
    };

    const addFindingList = (title, items, limit = 6) => {
      if (!Array.isArray(items) || items.length === 0) return;

      addText(title, {
        size: 10,
        bold: true,
        color: colors.black,
      });

      y += 2;

      items.slice(0, limit).forEach((item) => {
        const value =
          typeof item === "string"
            ? item
            : firstAvailable(item, [
                "description",
                "interpretation",
                "finding",
                "message",
                "title",
                "name",
              ]);

        if (value) {
          ensureSpace(9);
          addText(`• ${value}`, {
            size: 8,
            x: margin + 2,
            width: contentWidth - 4,
          });
          y += 1;
        }
      });

      y += 2;
    };

    const addSimpleChart = (title, series, field, chartColor) => {
      const points = (Array.isArray(series) ? series : [])
        .map((item, index) => ({
          index,
          value: chartNumber(item?.[field]),
          date: item?.date || "",
        }))
        .filter((item) => item.value !== null);

      if (points.length < 2) return;

      ensureSpace(72);

      addText(title, {
        size: 10,
        bold: true,
        color: colors.black,
      });

      y += 4;

      const chartX = margin + 4;
      const chartY = y;
      const chartWidth = contentWidth - 8;
      const chartHeight = 45;

      const values = points.map((point) => point.value);
      const minimum = Math.min(...values);
      const maximum = Math.max(...values);
      const range = maximum - minimum || 1;

      doc.setDrawColor(...colors.border);
      doc.setLineWidth(0.3);
      doc.line(
        chartX,
        chartY + chartHeight,
        chartX + chartWidth,
        chartY + chartHeight,
      );

      doc.line(chartX, chartY, chartX, chartY + chartHeight);

      const stride = Math.max(1, Math.ceil(points.length / 80));
      const sampled = points.filter(
        (point, index) => index % stride === 0 || index === points.length - 1,
      );

      doc.setDrawColor(...chartColor);
      doc.setLineWidth(0.8);

      for (let index = 1; index < sampled.length; index += 1) {
        const previous = sampled[index - 1];
        const current = sampled[index];

        const x1 =
          chartX +
          (previous.index / Math.max(points.length - 1, 1)) * chartWidth;

        const x2 =
          chartX +
          (current.index / Math.max(points.length - 1, 1)) * chartWidth;

        const y1 =
          chartY +
          chartHeight -
          ((previous.value - minimum) / range) * chartHeight;

        const y2 =
          chartY +
          chartHeight -
          ((current.value - minimum) / range) * chartHeight;

        doc.line(x1, y1, x2, y2);
      }

      doc.setFontSize(7);
      doc.setTextColor(...colors.muted);

      doc.text(displayNumber(maximum), chartX, chartY - 2);
      doc.text(displayNumber(minimum), chartX, chartY + chartHeight + 4);

      doc.text(
        `${points.length} observations`,
        chartX + chartWidth,
        chartY + chartHeight + 4,
        { align: "right" },
      );

      y += chartHeight + 12;
    };

    const summarizeObject = (object, title, limit = 8) => {
      if (!object || typeof object !== "object" || Array.isArray(object)) {
        return;
      }

      const excludedKeys = [
        "chart_data",
        "historical_data",
        "historical_chart_data",
        "future_predictions",
        "historical_volatility_data",
        "raw_data",
        "records",
        "articles",
        "news_articles",
        "items",
        "data",
        "technical_conditions",
      ];

      const rows = Object.entries(object)
        .filter(([key, value]) => {
          return (
            !excludedKeys.includes(key.toLowerCase()) &&
            value !== null &&
            value !== undefined &&
            typeof value !== "object"
          );
        })
        .slice(0, limit)
        .map(([key, value]) => ({
          label: key.replaceAll("_", " "),
          value: safeText(value),
        }));

      addMetricTable(title, rows);
    };

    // -----------------------------------------------------
    // COVER PAGE
    // -----------------------------------------------------

    doc.setFillColor(...colors.black);
    doc.rect(0, 0, pageWidth, pageHeight, "F");

    doc.setFillColor(...colors.gold);
    doc.rect(margin, 35, 2, 28, "F");

    doc.setFont("helvetica", "bold");
    doc.setFontSize(13);
    doc.setTextColor(...colors.gold);
    doc.text("MARKETMIND AI", margin + 7, 43);

    doc.setFontSize(25);
    doc.setTextColor(...colors.white);

    const coverTitle = doc.splitTextToSize(
      "AI STOCK RESEARCH REPORT",
      contentWidth - 12,
    );

    doc.text(coverTitle, margin + 7, 59);

    doc.setFontSize(19);
    doc.setTextColor(...colors.gold);

    const companyLines = doc.splitTextToSize(companyName, contentWidth - 14);

    doc.text(companyLines, margin + 7, 92);

    const detailsY = 125;

    const coverDetails = [
      ["TICKER", ticker],
      ["MARKET / EXCHANGE", market],
      ["ANALYSIS PERIOD", analysisPeriod],
      [
        "RESEARCH DATE",
        task.research_date
          ? new Date(task.research_date).toLocaleDateString("en-IN", {
              dateStyle: "long",
              timeZone: "Asia/Kolkata",
            })
          : "N/A",
      ],
      ["GENERATED AT", `${generatedAt} IST`],
    ];

    coverDetails.forEach(([label, value], index) => {
      const itemY = detailsY + index * 17;

      doc.setFont("helvetica", "bold");
      doc.setFontSize(8);
      doc.setTextColor(...colors.gold);
      doc.text(label, margin + 7, itemY);

      doc.setFont("helvetica", "normal");
      doc.setFontSize(10);
      doc.setTextColor(...colors.white);
      doc.text(String(value), margin + 7, itemY + 6);
    });

    doc.setDrawColor(...colors.darkGold);
    doc.line(margin + 7, pageHeight - 37, pageWidth - margin, pageHeight - 37);

    doc.setFont("helvetica", "normal");
    doc.setFontSize(8);
    doc.setTextColor(190, 190, 190);

    doc.text(
      "Research, analytics and market intelligence",
      margin + 7,
      pageHeight - 27,
    );

    doc.text(
      "CONFIDENTIAL · FOR INFORMATIONAL PURPOSES",
      margin + 7,
      pageHeight - 20,
    );

    // -----------------------------------------------------
    // EXECUTIVE OVERVIEW
    // -----------------------------------------------------

    addPage();

    addSection(
      "Executive Summary",
      "A consolidated overview of the available research findings.",
    );

    addMetricTable("Research Overview", [
      { label: "Company", value: companyName },
      { label: "Ticker", value: ticker },
      { label: "Market", value: market },
      { label: "Analysis Period", value: analysisPeriod },
      {
        label: "Research Status",
        value: task.status || reportData.status || "Available",
      },
      {
        label: "Technical Signal",
        value:
          firstAvailable(technicalSummary, ["signal", "analytical_signal"]) ||
          legacyTechnical.signal,
      },
      {
        label: "Technical Trend",
        value:
          firstAvailable(technicalSummary, ["trend", "trend_classification"]) ||
          legacyTechnical.trend,
      },
      {
        label: "Risk Classification",
        value:
          firstAvailable(technicalSummary, [
            "risk_level",
            "risk",
            "risk_classification",
          ]) || legacyTechnical.risk,
      },
      {
        label: "Prediction Direction",
        value: prediction.forecast_direction,
      },
    ]);

    addParagraph(
      "This report consolidates the available technical, fundamental, peer, news, prediction and risk analyses. Sections are included only when corresponding report data is available.",
    );

    // -----------------------------------------------------
    // TECHNICAL ANALYSIS
    // -----------------------------------------------------

    if (reportData.technical_analysis || technicalData) {
      addSection(
        "Technical Analysis",
        "Market price behaviour, momentum indicators and trading signals.",
      );

      addMetricTable("Technical Indicators", [
        {
          label: "Current Price",
          value: displayNumber(
            firstAvailable(technicalSummary, [
              "current_price",
              "close",
              "closing_price",
            ]) || legacyTechnical.currentPrice,
          ),
        },
        {
          label: "SMA 20",
          value: displayNumber(technicalSummary.sma_20),
        },
        {
          label: "SMA 50",
          value: displayNumber(technicalSummary.sma_50),
        },
        {
          label: "EMA 20",
          value: displayNumber(technicalSummary.ema_20),
        },
        {
          label: "EMA 50",
          value: displayNumber(technicalSummary.ema_50),
        },
        {
          label: "RSI (14)",
          value: displayNumber(
            firstAvailable(technicalSummary, ["rsi_14", "rsi"]) ||
              legacyTechnical.rsi,
          ),
        },
        {
          label: "MACD",
          value: displayNumber(technicalSummary.macd),
        },
        {
          label: "MACD Signal",
          value: displayNumber(technicalSummary.macd_signal),
        },
        {
          label: "MACD Histogram",
          value: displayNumber(technicalSummary.macd_histogram),
        },
        {
          label: "Daily Volatility",
          value: displayPercent(
            firstAvailable(technicalSummary, [
              "volatility",
              "daily_volatility",
            ]) || legacyTechnical.volatility,
          ),
        },
        {
          label: "Period Return",
          value: legacyTechnical.periodReturn,
        },
        {
          label: "Historical Records",
          value:
            technicalSeries.length || legacyTechnical.totalRecords || "N/A",
        },
      ]);

      addParagraph(
        firstAvailable(technicalSummary, [
          "interpretation",
          "overall_interpretation",
        ]) || legacyTechnical.interpretation,
      );

      addSimpleChart(
        "Historical Closing Price",
        technicalSeries,
        "close",
        colors.gold,
      );

      if (!technicalSeries.length && historicalPrices.length) {
        addSimpleChart(
          "Historical Closing Price",
          historicalPrices,
          "actual_price",
          colors.gold,
        );
      }
    }

    // -----------------------------------------------------
    // FUNDAMENTAL ANALYSIS
    // -----------------------------------------------------

    if (fundamental && Object.keys(fundamental).length > 0) {
      addSection(
        "Fundamental Analysis",
        "Financial performance, profitability, stability and valuation.",
      );

      addMetricTable("Company Information", [
        {
          label: "Company",
          value: fundamental.company?.company_name,
        },
        {
          label: "Sector",
          value: fundamental.company?.sector,
        },
        {
          label: "Industry",
          value: fundamental.company?.industry,
        },
      ]);

      addMetricTable("Financial Metrics", [
        {
          label: "Revenue Growth",
          value: displayPercent(revenue.revenue_growth),
        },
        {
          label: "Gross Profit Margin",
          value: displayPercent(profitability.gross_profit_margin),
        },
        {
          label: "Net Profit Margin",
          value: displayPercent(profitability.net_profit_margin),
        },
        {
          label: "EBITDA Margin",
          value: displayPercent(profitability.ebitda_margin),
        },
        {
          label: "Debt-to-Equity",
          value: displayNumber(stability.debt_to_equity_ratio),
        },
        {
          label: "Current Ratio",
          value: displayNumber(stability.current_ratio),
        },
        {
          label: "Operating Cash Flow",
          value: displayNumber(cashFlow.operating_cash_flow),
        },
        {
          label: "Free Cash Flow",
          value: displayNumber(cashFlow.free_cash_flow),
        },
        {
          label: "P/E Ratio",
          value: displayNumber(valuation.pe_ratio),
        },
        {
          label: "P/B Ratio",
          value: displayNumber(valuation.pb_ratio),
        },
        {
          label: "Return on Equity",
          value: displayPercent(valuation.roe_percentage),
        },
      ]);

      addMetricTable("Historical Performance", [
        {
          label: "Revenue Trend",
          value: historicalPerformance.revenue_trend,
        },
        {
          label: "Net Income Trend",
          value: historicalPerformance.net_income_trend,
        },
        {
          label: "Profitability Trend",
          value: historicalPerformance.profitability_trend,
        },
        {
          label: "Period Start",
          value: historicalPerformance.period_analyzed?.start_year,
        },
        {
          label: "Period End",
          value: historicalPerformance.period_analyzed?.end_year,
        },
      ]);

      if (fundamentalInterpretation) {
        Object.entries(fundamentalInterpretation).forEach(([key, value]) => {
          if (Array.isArray(value) && value.length > 0) {
            addFindingList(key.replaceAll("_", " ").toUpperCase(), value);
          } else if (typeof value === "string" && value) {
            addText(key.replaceAll("_", " "), {
              size: 9,
              bold: true,
            });
            addParagraph(value);
          }
        });
      }
    }

    // -----------------------------------------------------
    // PEER COMPARISON
    // -----------------------------------------------------

    if (peer && Object.keys(peer).length > 0) {
      addSection(
        "Peer Comparison",
        "Industry benchmarking using the available peer research.",
      );

      addMetricTable("Peer Analysis Overview", [
        {
          label: "Company",
          value: peer.company?.company_name || peer.company?.ticker,
        },
        {
          label: "Industry",
          value: peer.peer_discovery_details?.industry || peer.category,
        },
        {
          label: "Sector",
          value: peer.peer_discovery_details?.sector,
        },
        {
          label: "Comparison Available",
          value:
            peer.peer_comparison_available === true
              ? "Yes"
              : peer.peer_comparison_available === false
                ? "No"
                : "Not specified",
        },
      ]);

      summarizeObject(
        peer.summary || peer.comparison_summary || {},
        "Comparison Findings",
        8,
      );

      addParagraph(
        peer.interpretation || peer.analysis_summary || peer.conclusion,
      );
    }

    // -----------------------------------------------------
    // NEWS AND SENTIMENT
    // -----------------------------------------------------

    // -----------------------------------------------------
    // NEWS AND SENTIMENT
    // -----------------------------------------------------

    if (news && Object.keys(news).length > 0) {
      addSection(
        "News and Sentiment Analysis",
        "News collection, company relevance, sentiment classification and corporate event assessment.",
      );

      const newsArticles = Array.isArray(news.articles) ? news.articles : [];

      const relevanceDistribution = news.company_relevance_distribution || {};

      const sentimentDistribution = news.sentiment_distribution || {};

      const allArticlesSentiment =
        news.all_articles_sentiment_distribution || {};

      const eventDistribution = news.corporate_event_distribution || {};

      // Collection and relevance summary
      addMetricTable("News Collection Overview", [
        {
          label: "Articles Received",
          value: news.total_articles_received ?? newsArticles.length,
        },
        {
          label: "Articles Analyzed",
          value: news.total_articles_analyzed ?? 0,
        },
        {
          label: "Failed Articles",
          value: news.failed_articles ?? 0,
        },
        {
          label: "Relevant Articles",
          value: relevanceDistribution.relevant ?? 0,
        },
        {
          label: "Uncertain Articles",
          value: relevanceDistribution.uncertain ?? 0,
        },
        {
          label: "Not Relevant Articles",
          value: relevanceDistribution.not_relevant ?? 0,
        },
      ]);

      // Sentiment scope
      const confirmedSentimentScope =
        news.sentiment_distribution_scope ===
        "confirmed_relevant_articles_only";

      addMetricTable("Sentiment Analysis", [
        {
          label: "Sentiment Distribution Scope",
          value: confirmedSentimentScope
            ? "Confirmed relevant articles only"
            : "Analyzed articles",
        },
        {
          label: "Positive Articles",
          value: sentimentDistribution.positive ?? 0,
        },
        {
          label: "Negative Articles",
          value: sentimentDistribution.negative ?? 0,
        },
        {
          label: "Neutral Articles",
          value: sentimentDistribution.neutral ?? 0,
        },
        {
          label: "Unavailable Sentiment",
          value: sentimentDistribution.unavailable ?? 0,
        },
      ]);

      // Sentiment across all analyzed articles
      if (Object.keys(allArticlesSentiment).length > 0) {
        addMetricTable(
          "Sentiment Across All Analyzed Articles",
          Object.entries(allArticlesSentiment).map(([label, value]) => ({
            label: label.replaceAll("_", " "),
            value,
          })),
        );

        addParagraph(
          "This distribution includes relevant, uncertain and unrelated articles. It should not be interpreted as company-specific sentiment.",
        );
      }

      // Corporate event distribution
      if (Object.keys(eventDistribution).length > 0) {
        addMetricTable(
          "Corporate Event Distribution",
          Object.entries(eventDistribution).map(([label, value]) => ({
            label: label.replaceAll("_", " "),
            value,
          })),
        );
      }

      // Selected news article headlines
      if (newsArticles.length > 0) {
        const selectedArticles = [
          ...newsArticles.filter(
            (article) => article.company_relevance?.relevance === "relevant",
          ),
          ...newsArticles.filter(
            (article) => article.company_relevance?.relevance !== "relevant",
          ),
        ].slice(0, 5);

        const articleFindings = selectedArticles.map((article, index) => {
          const publisher = article.publisher || "Unknown publisher";

          const relevance = article.company_relevance?.relevance || "uncertain";

          const sentiment =
            article.sentiment_analysis?.sentiment || "unavailable";

          const headline = article.headline || "Headline unavailable";

          const official =
            article.official_announcement_analysis
              ?.is_official_announcement_source === true
              ? "Official source match"
              : "Official source not confirmed";

          return (
            `${index + 1}. ${headline} | ` +
            `Publisher: ${publisher} | ` +
            `Relevance: ${relevance} | ` +
            `Sentiment: ${sentiment} | ` +
            `${official}`
          );
        });

        addFindingList("Selected Analyzed News Articles", articleFindings);
      }

      // News interpretation
      addParagraph(
        "Sentiment classification describes the language and tone of an article. It does not establish the truth of its claims or guarantee stock-price movement. Uncertain and unrelated articles should not be interpreted as confirmed company-specific news.",
      );

      addParagraph(
        "An official source match identifies a configured company, exchange or regulatory domain. It does not independently verify the content or claims of an announcement.",
      );
    }

    // -----------------------------------------------------
    // RISK ANALYSIS
    // -----------------------------------------------------

    if (risk && Object.keys(risk).length > 0) {
      addSection(
        "Risk Analysis",
        "Assessment of historical, financial, sector and model-based risk.",
      );

      addMetricTable("Risk Overview", [
        {
          label: "Analysis Status",
          value: risk.analysis_status,
        },
        {
          label: "Overall Risk",
          value:
            risk.overall_risk_level ||
            risk.risk_level ||
            risk.predicted_risk_level,
        },
        {
          label: "Sector",
          value: risk.sector,
        },
        {
          label: "Total Components",
          value: riskSummary.total_components,
        },
        {
          label: "Successful Components",
          value: riskSummary.successful_components,
        },
        {
          label: "Warning Components",
          value: riskSummary.warning_components,
        },
        {
          label: "Failed Components",
          value: riskSummary.failed_components,
        },
      ]);

      Object.entries(riskAnalyses).forEach(([key, component]) => {
        if (
          !component ||
          typeof component !== "object" ||
          key.toLowerCase() === "alternative_scenarios"
        ) {
          return;
        }

        summarizeObject(component, key.replaceAll("_", " ").toUpperCase(), 5);
      });

      addParagraph(
        risk.overall_interpretation || risk.interpretation || risk.conclusion,
      );
    }

    // -----------------------------------------------------
    // PREDICTION ANALYSIS
    // -----------------------------------------------------

    if (prediction && Object.keys(prediction).length > 0) {
      addSection(
        "Prediction Analysis",
        "Machine-learning forecast estimates and their evaluation limitations.",
      );

      addMetricTable("Forecast Summary", [
        {
          label: "Forecast Direction",
          value: prediction.forecast_direction,
        },
        {
          label: "Predicted Return (21 Sessions)",
          value: displayPercent(prediction.predicted_return_percentage),
        },
        {
          label: "Predicted Price",
          value: prediction.currency
            ? `${prediction.currency} ${displayNumber(
                prediction.predicted_price,
              )}`
            : displayNumber(prediction.predicted_price),
        },
        {
          label: "Estimated Lower Price",
          value: displayNumber(prediction.estimated_lower_price),
        },
        {
          label: "Estimated Upper Price",
          value: displayNumber(prediction.estimated_upper_price),
        },
        {
          label: "Selected Model",
          value: prediction.selected_model,
        },
        {
          label: "Baseline Comparison",
          value:
            prediction.model_beats_baseline === true
              ? "Outperformed baselines"
              : prediction.model_beats_baseline === false
                ? "Did not outperform baselines"
                : "Not available",
        },
        {
          label: "Reliability",
          value: prediction.reliability_status,
        },
      ]);

      addSimpleChart(
        "Future Price Forecast",
        forecastPrices,
        "predicted_price",
        colors.green,
      );

      addParagraph(prediction.forecast_path_method);
      addParagraph(prediction.uncertainty?.interpretation);
      addParagraph(prediction.disclaimer);
    }

    // -----------------------------------------------------
    // SUPERVISOR EXECUTION
    // -----------------------------------------------------

    if (execution && Object.keys(execution).length > 0) {
      addSection(
        "Supervisor Execution",
        "Summary of specialist-agent execution and orchestration.",
      );

      addMetricTable("Execution Overview", [
        {
          label: "Overall Status",
          value: execution.overall_status || execution.status,
        },
        {
          label: "Execution Mode",
          value: execution.execution_mode,
        },
        {
          label: "Total Agent Duration",
          value: execution.total_agent_execution_duration_sec
            ? `${execution.total_agent_execution_duration_sec} seconds`
            : null,
        },
      ]);

      const statuses = execution.agent_statuses || {};
      const retries = execution.retry_counts || {};
      const durations = execution.agent_durations_sec || {};

      addMetricTable(
        "Specialist Agent Results",
        Object.keys(statuses).map((agent) => ({
          label: agent.replaceAll("_", " ").toUpperCase(),
          value: [
            safeText(statuses[agent]),
            `Retries: ${retries[agent] ?? 0}`,
            durations[agent] !== undefined ? `${durations[agent]} sec` : "",
          ]
            .filter(Boolean)
            .join(" | "),
        })),
      );

      addFindingList(
        "Detected Conflicts",
        reportData.conflicts || execution.conflicts || [],
      );

      addFindingList(
        "Missing Information",
        reportData.missing_information || execution.missing_information || [],
      );
    }

    // -----------------------------------------------------
    // DISCLAIMER
    // -----------------------------------------------------

    addSection("Important Disclaimer");

    addParagraph(
      "This report is generated from available market, financial, news and analytical data. Historical performance and technical indicators do not guarantee future results. Machine-learning forecasts are estimates and may contain significant uncertainty. Forecast ranges should not be interpreted as guaranteed outcomes or calibrated confidence intervals unless explicitly established by the underlying model.",
    );

    addParagraph(
      "This document is for informational and research purposes only. It is not personalized investment advice, a recommendation to buy or sell securities, or a guarantee of investment performance. Users should independently verify information and consider their own financial circumstances before making investment decisions.",
    );

    // -----------------------------------------------------
    // PAGE FOOTERS
    // -----------------------------------------------------

    const totalPages = doc.internal.getNumberOfPages();

    for (let page = 2; page <= totalPages; page += 1) {
      doc.setPage(page);

      doc.setDrawColor(...colors.border);
      doc.setLineWidth(0.3);

      doc.line(margin, pageHeight - 13, pageWidth - margin, pageHeight - 13);

      doc.setFont("helvetica", "normal");
      doc.setFontSize(7);
      doc.setTextColor(...colors.muted);

      doc.text(
        `${ticker} · MarketMind AI · Generated ${generatedAt} IST`,
        margin,
        pageHeight - 8,
      );

      doc.text(
        `Page ${page - 1} of ${totalPages - 1}`,
        pageWidth - margin,
        pageHeight - 8,
        { align: "right" },
      );
    }

    doc.save(`${ticker}_Research_Report.pdf`);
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

      {/* Live Supervisor Orchestration Modal */}
      {activeExecution && (
        <div
          className="supervisor-live-overlay"
          onClick={() => setActiveExecution(null)}
        >
          <div
            className="supervisor-live-modal"
            onClick={(event) => event.stopPropagation()}
          >
            <button
              className="supervisor-live-close"
              onClick={() => setActiveExecution(null)}
              aria-label="Close orchestration modal"
            >
              ×
            </button>

            {(() => {
              const task = researchTasks.find(
                (item) => item.research_id === activeExecution.researchId,
              );

              const agents = [
                { name: "technical", label: "Technical Analysis" },
                { name: "fundamental", label: "Fundamental Analysis" },
                { name: "news", label: "News & Sentiment" },
                { name: "risk", label: "Risk Analysis" },
              ];

              const agentRecords = executionStatus?.agents || [];

              const researchStatus = String(
                executionStatus?.research_status || task?.status || "Pending",
              ).toLowerCase();

              const isCompleted = researchStatus === "completed";
              const isFailed = ["failed", "cancelled"].includes(researchStatus);

              const completedCount = agents.filter((agent) =>
                agentRecords.some(
                  (record) =>
                    record.agent_name === agent.name &&
                    record.status?.toLowerCase() === "completed",
                ),
              ).length;

              const progress = (completedCount / agents.length) * 100;

              const formatDuration = (seconds) => {
                if (seconds === null || seconds === undefined) return "—";

                const value = Math.max(0, Number(seconds));

                if (!Number.isFinite(value)) return "—";

                if (value < 60) {
                  return `${value.toFixed(1)}s`;
                }

                const totalSeconds = Math.floor(value);
                const minutes = Math.floor(totalSeconds / 60);
                const remainingSeconds = totalSeconds % 60;

                return `${minutes}m ${remainingSeconds}s`;
              };

              const elapsedSeconds = task?.research_date
                ? Math.max(
                    0,
                    Math.floor(
                      (Date.now() - new Date(task.research_date).getTime()) /
                        1000,
                    ),
                  )
                : null;

              return (
                <>
                  <div className="supervisor-live-header">
                    <span className="supervisor-live-eyebrow">
                      LANGGRAPH MULTI-AGENT SYSTEM
                    </span>

                    <h2>Research Orchestration</h2>

                    <p>
                      {task
                        ? `${task.company_name} (${task.ticker})`
                        : `Research ID: ${activeExecution.researchId}`}
                    </p>

                    <span
                      className={`supervisor-live-status ${researchStatus}`}
                    >
                      {researchStatus.toUpperCase()}
                    </span>
                  </div>

                  <div className="supervisor-live-metrics">
                    <div>
                      <span>Agents completed</span>
                      <strong>
                        {completedCount}/{agents.length}
                      </strong>
                    </div>

                    <div>
                      <span>Elapsed time</span>
                      <strong>
                        {elapsedSeconds === null
                          ? "Calculating..."
                          : formatDuration(elapsedSeconds)}
                      </strong>
                    </div>

                    <div>
                      <span>Agent duration total</span>
                      <strong>
                        {formatDuration(
                          agentRecords.reduce(
                            (total, agent) =>
                              total + (Number(agent.duration_sec) || 0),
                            0,
                          ),
                        )}
                      </strong>
                    </div>
                  </div>

                  <div className="supervisor-live-progress">
                    <div className="supervisor-live-progress-label">
                      <span>Overall agent progress</span>
                      <strong>{Math.round(progress)}%</strong>
                    </div>

                    <div className="supervisor-live-progress-track">
                      <div
                        className="supervisor-live-progress-fill"
                        style={{ width: `${progress}%` }}
                      />
                    </div>
                  </div>

                  <div className="supervisor-live-agent-list">
                    {agents.map((agent) => {
                      const record = agentRecords.find(
                        (item) => item.agent_name === agent.name,
                      );

                      const status = record?.status || "Waiting";

                      return (
                        <article
                          className="supervisor-live-agent"
                          key={agent.name}
                        >
                          <div className="supervisor-live-agent-heading">
                            <div>
                              <h3>{agent.label}</h3>
                              <span>{agent.name}</span>
                            </div>

                            <span
                              className={`supervisor-live-agent-status ${status.toLowerCase()}`}
                            >
                              {status}
                            </span>
                          </div>

                          <div className="supervisor-live-agent-details">
                            <span>Retries: {record?.retry_count ?? 0}</span>

                            <span>
                              Duration: {formatDuration(record?.duration_sec)}
                            </span>
                          </div>

                          {record?.attempts?.length > 0 && (
                            <div className="supervisor-live-attempts">
                              {record.attempts.map((attempt) => (
                                <div key={attempt.attempt_number}>
                                  Attempt {attempt.attempt_number}:{" "}
                                  {attempt.status} —{" "}
                                  {formatDuration(attempt.duration_sec)}
                                  {attempt.error && <p>{attempt.error}</p>}
                                </div>
                              ))}
                            </div>
                          )}

                          {record?.error && (
                            <p className="supervisor-live-error">
                              {record.error}
                            </p>
                          )}
                        </article>
                      );
                    })}
                  </div>

                  {executionError && (
                    <p className="supervisor-live-error">{executionError}</p>
                  )}

                  {isCompleted && (
                    <div className="supervisor-live-complete">
                      <h3>Research completed successfully</h3>
                      <p>All available research results have been processed.</p>
                    </div>
                  )}

                  {isFailed && (
                    <div className="supervisor-live-error">
                      Research ended with status: {researchStatus}.
                    </div>
                  )}

                  <div className="supervisor-live-actions">
                    {isCompleted && task?.report_content && (
                      <>
                        <button
                          className="supervisor-live-view-button"
                          onClick={() => {
                            setSelectedReport(task);
                            setActiveExecution(null);
                          }}
                        >
                          View Report
                        </button>

                        <button
                          className="supervisor-live-pdf-button"
                          onClick={() => downloadResearchReport(task)}
                        >
                          Download PDF
                        </button>
                      </>
                    )}

                    <button
                      className="supervisor-live-dismiss-button"
                      onClick={() => setActiveExecution(null)}
                    >
                      {isCompleted || isFailed ? "Close" : "Run in Background"}
                    </button>
                  </div>
                </>
              );
            })()}
          </div>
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
            {/* Supervisor Agent Execution */}
            <SupervisorExecution report={selectedReportData} />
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
                    <strong>{technicalSummaryData.trend || "N/A"}</strong>
                  </div>

                  <div className="report-metric-card">
                    <span>Risk Level</span>
                    <strong>{technicalSummaryData.risk_level || "N/A"}</strong>
                  </div>

                  <div className="report-metric-card">
                    <span>Analytical Signal</span>
                    <strong>{technicalSummaryData.signal || "N/A"}</strong>
                  </div>

                  <div className="report-metric-card">
                    <span>Interpretation</span>
                    <strong>
                      {technicalSummaryData.interpretation || "N/A"}
                    </strong>
                  </div>

                  <div className="report-metric-card">
                    <span>Bullish Conditions</span>
                    <strong>
                      {technicalSummaryData.bullish_conditions ?? 0}
                    </strong>
                  </div>

                  <div className="report-metric-card">
                    <span>Bearish Conditions</span>
                    <strong>
                      {technicalSummaryData.bearish_conditions ?? 0}
                    </strong>
                  </div>
                </div>

                <p>
                  Total Historical Records:{" "}
                  {technicalSummaryData.total_records ?? "N/A"}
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

            {/* Historical Market Data and Future Forecast Charts */}
            {predictionAnalysis && (
              <div className="report-content prediction-visualization-section">
                <div className="prediction-section-heading">
                  <span className="prediction-eyebrow">
                    MARKETMIND AI · MARKET OUTLOOK
                  </span>
                  <h3>Historical Performance & Future Outlook</h3>
                  <p>
                    Charts below use the historical price, rolling volatility,
                    and future forecast series saved by the prediction agent.
                  </p>
                </div>

                {/* Historical price chart */}
                <div className="prediction-chart-block">
                  <div className="prediction-chart-heading">
                    <div>
                      <h4>Historical Stock Price</h4>
                      <p>Actual closing-price history</p>
                    </div>
                    <span className="prediction-chart-count">
                      {historicalPriceData.length.toLocaleString()} observations
                    </span>
                  </div>

                  {historicalPriceData.length > 0 ? (
                    <div className="report-chart-container prediction-chart-container">
                      <ResponsiveContainer width="100%" height={330}>
                        <LineChart data={historicalPriceData}>
                          <CartesianGrid strokeDasharray="3 3" />
                          <XAxis
                            dataKey="date"
                            tick={{ fontSize: 11 }}
                            minTickGap={35}
                          />
                          <YAxis
                            domain={["auto", "auto"]}
                            tick={{ fontSize: 11 }}
                            tickFormatter={(value) => formatNumber(value)}
                          />
                          <Tooltip
                            labelFormatter={(label) => `Date: ${label}`}
                            formatter={(value) => [
                              formatNumber(value),
                              `Actual Price (${predictionAnalysis.currency || "currency"})`,
                            ]}
                          />
                          <Legend />
                          <Line
                            type="monotone"
                            dataKey="actual_price"
                            name="Actual Price"
                            stroke="#d8b45a"
                            strokeWidth={2}
                            dot={false}
                            activeDot={{ r: 4 }}
                            connectNulls={false}
                          />
                        </LineChart>
                      </ResponsiveContainer>
                    </div>
                  ) : (
                    <p className="prediction-empty-message">
                      Historical price chart data is unavailable in this report.
                    </p>
                  )}
                </div>

                {/* Historical rolling volatility chart */}
                <div className="prediction-chart-block">
                  <div className="prediction-chart-heading">
                    <div>
                      <h4>Historical Rolling Volatility</h4>
                      <p>20-session and 60-session volatility series</p>
                    </div>
                    <span className="prediction-chart-count">
                      {historicalVolatilityData.length.toLocaleString()}{" "}
                      observations
                    </span>
                  </div>

                  {historicalVolatilityData.length > 0 ? (
                    <div className="report-chart-container prediction-chart-container">
                      <ResponsiveContainer width="100%" height={330}>
                        <LineChart data={historicalVolatilityData}>
                          <CartesianGrid strokeDasharray="3 3" />
                          <XAxis
                            dataKey="date"
                            tick={{ fontSize: 11 }}
                            minTickGap={35}
                          />
                          <YAxis
                            domain={["auto", "auto"]}
                            tick={{ fontSize: 11 }}
                            tickFormatter={(value) => `${formatNumber(value)}%`}
                          />
                          <Tooltip
                            labelFormatter={(label) => `Date: ${label}`}
                            formatter={(value, name) => [
                              value === null || value === undefined
                                ? "N/A"
                                : `${formatNumber(value)}%`,
                              name,
                            ]}
                          />
                          <Legend />
                          <Line
                            type="monotone"
                            dataKey="volatility_20"
                            name="20-Session Volatility"
                            stroke="#d8b45a"
                            strokeWidth={2}
                            dot={false}
                            connectNulls={false}
                          />
                          <Line
                            type="monotone"
                            dataKey="volatility_60"
                            name="60-Session Volatility"
                            stroke="#60a5fa"
                            strokeWidth={2}
                            dot={false}
                            connectNulls={false}
                          />
                        </LineChart>
                      </ResponsiveContainer>
                    </div>
                  ) : (
                    <p className="prediction-empty-message">
                      Historical volatility time-series data is unavailable in
                      this report.
                    </p>
                  )}
                </div>

                {/* Forecast summary and 100-session forecast chart */}
                <div className="prediction-chart-block">
                  <div className="prediction-chart-heading">
                    <div>
                      <h4>Future Price Forecast</h4>
                      <p>
                        Model-estimated price by trading-session horizon; this
                        is a horizon curve, not a recursive daily simulation.
                      </p>
                    </div>
                    <span className="prediction-chart-count">
                      {futurePredictionData.length} forecast sessions
                    </span>
                  </div>

                  <div className="report-metrics-grid prediction-summary-grid">
                    <div className="report-metric-card">
                      <span>Forecast Direction</span>
                      <strong>
                        {predictionAnalysis.forecast_direction || "N/A"}
                      </strong>
                    </div>
                    <div className="report-metric-card">
                      <span>21-Session Predicted Return</span>
                      <strong>
                        {formatPercentage(
                          predictionAnalysis.predicted_return_percentage,
                        )}
                      </strong>
                    </div>
                    <div className="report-metric-card">
                      <span>21-Session Predicted Price</span>
                      <strong>
                        {predictionAnalysis.currency || ""}{" "}
                        {formatNumber(predictionAnalysis.predicted_price)}
                      </strong>
                    </div>
                    <div className="report-metric-card">
                      <span>Estimated 21-Session Range</span>
                      <strong>
                        {formatNumber(predictionAnalysis.estimated_lower_price)}{" "}
                        –{" "}
                        {formatNumber(predictionAnalysis.estimated_upper_price)}
                      </strong>
                    </div>
                    <div className="report-metric-card">
                      <span>Selected Model</span>
                      <strong>
                        {predictionAnalysis.selected_model || "N/A"}
                      </strong>
                    </div>
                    <div className="report-metric-card">
                      <span>Baseline Comparison</span>
                      <strong>
                        {predictionAnalysis.model_beats_baseline === true
                          ? "Outperformed baselines"
                          : predictionAnalysis.model_beats_baseline === false
                            ? "Did not outperform baselines"
                            : "Not available"}
                      </strong>
                    </div>
                  </div>

                  {futurePredictionData.length > 0 ? (
                    <div className="report-chart-container prediction-chart-container">
                      <ResponsiveContainer width="100%" height={360}>
                        <LineChart data={futurePredictionData}>
                          <CartesianGrid strokeDasharray="3 3" />
                          <XAxis
                            dataKey="date"
                            tick={{ fontSize: 11 }}
                            minTickGap={30}
                          />
                          <YAxis
                            domain={["auto", "auto"]}
                            tick={{ fontSize: 11 }}
                            tickFormatter={(value) => formatNumber(value)}
                          />
                          <Tooltip
                            labelFormatter={(label, payload) => {
                              const session = payload?.[0]?.payload?.session;
                              return session
                                ? `Session ${session} · ${label}`
                                : `Date: ${label}`;
                            }}
                            formatter={(value, name) => [
                              formatNumber(value),
                              name,
                            ]}
                          />
                          <Legend />
                          <Line
                            type="monotone"
                            dataKey="predicted_price"
                            name="Predicted Price"
                            stroke="#d8b45a"
                            strokeWidth={2.5}
                            strokeDasharray="7 4"
                            dot={false}
                            activeDot={{ r: 5 }}
                            connectNulls={false}
                          />
                        </LineChart>
                      </ResponsiveContainer>
                    </div>
                  ) : (
                    <p className="prediction-empty-message">
                      Future prediction data is unavailable in this report.
                    </p>
                  )}

                  <div className="prediction-method-note">
                    <strong>Forecast interpretation</strong>
                    <p>
                      {predictionAnalysis.forecast_path_method ||
                        "The forecast is generated from the model's saved future prediction series."}
                    </p>
                    {predictionAnalysis.uncertainty?.interpretation && (
                      <p>
                        <strong>Uncertainty:</strong>{" "}
                        {predictionAnalysis.uncertainty.interpretation}
                      </p>
                    )}
                    <p>
                      {predictionAnalysis.disclaimer ||
                        "Machine-learning forecasts are estimates and do not guarantee future market performance."}
                    </p>
                  </div>
                </div>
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
            <div className="report-content professional-peer-report">
              <div className="peer-report-heading">
                <div>
                  <span className="peer-report-eyebrow">
                    MARKETMIND AI · INDUSTRY RESEARCH
                  </span>
                  <h3>Peer Comparison</h3>
                  <p>
                    Financial benchmarking against dynamically discovered
                    companies in the same industry.
                  </p>
                </div>
              </div>

              {peerComparison?.peer_comparison_available ? (
                <>
                  {/* Company and discovery overview */}
                  <div className="peer-discovery-overview">
                    <div className="peer-discovery-card">
                      <span>Company</span>
                      <strong>
                        {peerComparison.company?.company_name ||
                          peerComparison.company?.ticker ||
                          selectedReport.ticker}
                      </strong>
                      <small>{peerComparison.company?.ticker || "N/A"}</small>
                    </div>

                    <div className="peer-discovery-card">
                      <span>Industry</span>
                      <strong>
                        {peerComparison.peer_discovery_details?.industry ||
                          peerComparison.category ||
                          "N/A"}
                      </strong>
                    </div>

                    <div className="peer-discovery-card">
                      <span>Sector</span>
                      <strong>
                        {peerComparison.peer_discovery_details?.sector || "N/A"}
                      </strong>
                    </div>

                    <div className="peer-discovery-card">
                      <span>Exchange</span>
                      <strong>
                        {peerComparison.peer_discovery_details?.exchange ||
                          "N/A"}
                      </strong>
                    </div>

                    <div className="peer-discovery-card">
                      <span>Discovery Method</span>
                      <strong>
                        {peerComparison.peer_discovery_method || "N/A"}
                      </strong>
                    </div>

                    <div className="peer-discovery-card">
                      <span>Candidates Discovered</span>
                      <strong>
                        {peerComparison.peer_discovery_details
                          ?.candidates_discovered ?? "N/A"}
                      </strong>
                    </div>

                    <div className="peer-discovery-card">
                      <span>Profiles Checked</span>
                      <strong>
                        {peerComparison.peer_discovery_details
                          ?.new_profiles_checked ?? "N/A"}
                      </strong>
                    </div>

                    <div className="peer-discovery-card">
                      <span>Valid Peers</span>
                      <strong>
                        {peerComparison.peer_count ??
                          peerComparison.peers?.length ??
                          0}
                      </strong>
                    </div>
                  </div>

                  {/* Peer similarity ranking */}
                  <div className="peer-ranking-section">
                    <h4>Peer Similarity Ranking</h4>

                    {peerComparison.peers?.length > 0 ? (
                      <div className="peer-ranking-grid">
                        {peerComparison.peers.map((peer, index) => (
                          <div
                            className="peer-ranking-card"
                            key={peer.ticker || index}
                          >
                            <div className="peer-ranking-top">
                              <span className="peer-ranking-number">
                                #{index + 1}
                              </span>
                              <span className="peer-ranking-ticker">
                                {peer.ticker || "N/A"}
                              </span>
                            </div>

                            <h5>
                              {peer.company_name ||
                                peer.ticker ||
                                "Unknown Company"}
                            </h5>

                            <div className="peer-score-block">
                              <div className="peer-score-label">
                                <span>Financial Similarity</span>
                                <strong>
                                  {peer.financial_similarity != null
                                    ? `${formatNumber(peer.financial_similarity)}%`
                                    : "N/A"}
                                </strong>
                              </div>

                              {peer.financial_similarity != null && (
                                <div className="peer-score-track">
                                  <div
                                    className="peer-score-fill"
                                    style={{
                                      width: `${Math.min(
                                        100,
                                        Math.max(
                                          0,
                                          Number(peer.financial_similarity),
                                        ),
                                      )}%`,
                                    }}
                                  />
                                </div>
                              )}
                            </div>

                            <div className="peer-score-secondary">
                              <span>Market-cap Similarity</span>
                              <strong>
                                {peer.market_cap_similarity != null
                                  ? `${formatNumber(peer.market_cap_similarity)}%`
                                  : "N/A"}
                              </strong>
                            </div>

                            <div className="peer-score-secondary">
                              <span>Comparable Metrics</span>
                              <strong>
                                {peer.comparable_metrics ?? "N/A"} / 7
                              </strong>
                            </div>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <p>No individual peer records are available.</p>
                    )}
                  </div>

                  {/* Financial metric comparison */}
                  <div className="peer-financial-comparison">
                    <h4>Financial Metrics Comparison</h4>

                    <p>
                      Compare financial indicators of the selected company with
                      its discovered industry peers.
                    </p>

                    <div className="research-table-container">
                      <table className="research-table">
                        <thead>
                          <tr>
                            <th>Financial Metric</th>
                            <th>
                              {peerComparison.company?.ticker || "Company"}
                            </th>

                            {peerComparison.peers?.map((peer, index) => (
                              <th key={peer.ticker || index}>
                                {peer.ticker || `Peer ${index + 1}`}
                              </th>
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
                                {peerComparison.company?.metrics?.[
                                  metric.key
                                ] != null
                                  ? `${formatNumber(
                                      peerComparison.company.metrics[
                                        metric.key
                                      ],
                                    )}${metric.suffix}`
                                  : "N/A"}
                              </td>

                              {peerComparison.peers?.map((peer, index) => (
                                <td key={peer.ticker || index}>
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
                  </div>

                  <div className="peer-comparison-disclaimer">
                    <strong>Interpretation Note</strong>
                    <p>
                      Similarity scores represent comparisons based on available
                      financial metrics and market capitalization. They are not
                      investment ratings, predictions, or guarantees of future
                      performance. Missing financial data may affect
                      comparability.
                    </p>
                  </div>
                </>
              ) : (
                <p className="fundamental-empty-message">
                  {peerComparison?.message ||
                    "Peer comparison is currently unavailable for this report."}
                </p>
              )}
            </div>

            {/* =====================================================
    RISK ANALYSIS REPORT
===================================================== */}

            {/* =====================================================
    PROFESSIONAL RISK ANALYSIS REPORT
===================================================== */}

            <div className="report-content professional-risk-report">
              <div className="risk-report-heading">
                <div>
                  <span className="risk-report-eyebrow">
                    MARKETMIND AI · RISK RESEARCH
                  </span>

                  <h3>Risk Analysis Report</h3>

                  <p>
                    Comprehensive assessment of historical, financial,
                    sector-specific, data-quality, and machine-learning risk
                    indicators.
                  </p>
                </div>

                <span
                  className={`risk-status-badge ${String(
                    riskAnalysis?.analysis_status || "unavailable",
                  ).toLowerCase()}`}
                >
                  {riskAnalysis?.analysis_status || "Unavailable"}
                </span>
              </div>

              {riskAnalysis &&
              riskAnalysis.risk_analysis_available !== false ? (
                <>
                  {/* Overall Risk Summary */}

                  <div className="report-metrics-grid">
                    <div className="report-metric-card">
                      <span>Total Components</span>
                      <strong>{riskSummary.total_components ?? 0}</strong>
                    </div>

                    <div className="report-metric-card">
                      <span>Successful</span>
                      <strong>{riskSummary.successful_components ?? 0}</strong>
                    </div>

                    <div className="report-metric-card">
                      <span>Warnings</span>
                      <strong>{riskSummary.warning_components ?? 0}</strong>
                    </div>

                    <div className="report-metric-card">
                      <span>Failed</span>
                      <strong>{riskSummary.failed_components ?? 0}</strong>
                    </div>

                    <div className="report-metric-card">
                      <span>Unavailable</span>
                      <strong>{riskSummary.unavailable_components ?? 0}</strong>
                    </div>

                    <div className="report-metric-card">
                      <span>Sector</span>
                      <strong>{riskAnalysis.sector || "N/A"}</strong>
                    </div>
                  </div>

                  {/* Individual Risk Components */}

                  <div className="risk-components-section">
                    <h4>Risk Assessment Components</h4>

                    {Object.keys(riskAnalyses).length > 0 ? (
                      Object.entries(riskAnalyses)
                        .filter(
                          ([key]) =>
                            key.toLowerCase() !== "alternative_scenarios",
                        )
                        .map(([key, component]) => {
                          const componentStatus = String(
                            component?.status ||
                              component?.analysis_status ||
                              component?.service_status ||
                              "unavailable",
                          ).toLowerCase();

                          const componentTitle = formatRiskLabel(key);
                          const normalizedKey = key.toLowerCase();
                          const isDataQuality =
                            normalizedKey.includes("data_quality");

                          // Identify each custom visualization.
                          const isMLComponent =
                            normalizedKey.includes("ml_risk_prediction");
                          const isHistoricalVolatility = normalizedKey.includes(
                            "historical_volatility",
                          );
                          const isMaximumDrawdown =
                            normalizedKey.includes("maximum_drawdown");
                          const isFinancialRisks =
                            normalizedKey.includes("financial_risks");
                          const isSectorRisks =
                            normalizedKey.includes("sector_risks");
                          const isAgentConflicts =
                            normalizedKey.includes("agent_conflicts");

                          // Remove metadata fields before passing data to visualizations.
                          const componentData = Object.fromEntries(
                            Object.entries(component || {}).filter(
                              ([field]) =>
                                !["status", "message", "error"].includes(
                                  field.toLowerCase(),
                                ),
                            ),
                          );

                          const dataQualityData = isDataQuality
                            ? componentData
                            : {};

                          const dataQualityStatus = String(
                            dataQualityData.data_quality_status ||
                              "unavailable",
                          ).toLowerCase();

                          const dataQualityIssues = Array.isArray(
                            dataQualityData.issues,
                          )
                            ? dataQualityData.issues
                            : [];

                          const dataQualityObservations = Array.isArray(
                            dataQualityData.observations,
                          )
                            ? dataQualityData.observations
                            : [];

                          const missingSections = Array.isArray(
                            dataQualityData.missing_sections,
                          )
                            ? dataQualityData.missing_sections
                            : [];

                          const outdatedSections = Array.isArray(
                            dataQualityData.outdated_sections,
                          )
                            ? dataQualityData.outdated_sections
                            : [];

                          const freshnessThresholds =
                            dataQualityData.freshness_thresholds || {};

                          const totalQualityIssues = Number(
                            dataQualityData.total_issues ??
                              dataQualityIssues.length,
                          );

                          const highQualityIssues = Number(
                            dataQualityData.high_severity_issues ?? 0,
                          );

                          const mediumQualityIssues = Number(
                            dataQualityData.medium_severity_issues ?? 0,
                          );

                          const lowQualityIssues = Number(
                            dataQualityData.low_severity_issues ?? 0,
                          );

                          const getDataQualitySeverityClass = (severity) => {
                            const normalizedSeverity = String(
                              severity || "unknown",
                            ).toLowerCase();

                            if (normalizedSeverity === "high") return "high";
                            if (normalizedSeverity === "medium")
                              return "medium";
                            if (normalizedSeverity === "low") return "low";

                            return "unknown";
                          };

                          // =========================================
                          // AGENT CONFLICTS DATA
                          // IMPORTANT: componentData must be declared first.
                          // =========================================

                          const agentConflictData = isAgentConflicts
                            ? componentData
                            : {};

                          const detectedConflicts = Array.isArray(
                            agentConflictData.conflicts,
                          )
                            ? agentConflictData.conflicts
                            : [];

                          const technicalFundamental =
                            agentConflictData.technical_fundamental_analysis ||
                            {};

                          const technicalPrediction =
                            agentConflictData.technical_prediction_analysis ||
                            {};

                          const agentObservations = Array.isArray(
                            agentConflictData.observations,
                          )
                            ? agentConflictData.observations
                            : [];

                          const agentMissingData = Array.isArray(
                            agentConflictData.missing_data,
                          )
                            ? agentConflictData.missing_data
                            : [];

                          const conflictCount = Number.isFinite(
                            Number(agentConflictData.conflict_count),
                          )
                            ? Number(agentConflictData.conflict_count)
                            : detectedConflicts.length;

                          const conflictDetected =
                            typeof agentConflictData.conflict_detected ===
                            "boolean"
                              ? agentConflictData.conflict_detected
                              : conflictCount > 0;

                          const technicalDirection =
                            technicalPrediction.technical_direction ||
                            technicalFundamental.technical_direction ||
                            "unavailable";

                          const predictionDirection =
                            technicalPrediction.prediction_direction ||
                            "unavailable";

                          const fundamentalDirection =
                            technicalFundamental.fundamental_direction ||
                            "unavailable";

                          const predictionBeatsBaseline =
                            technicalPrediction.prediction_model_beats_baseline;

                          // Safely retrieve numeric values from the backend response.
                          const getNumericValue = (...values) => {
                            for (const value of values) {
                              if (
                                value !== null &&
                                value !== undefined &&
                                value !== "" &&
                                Number.isFinite(Number(value))
                              ) {
                                return Number(value);
                              }
                            }

                            return null;
                          };

                          // =========================================
                          // HISTORICAL VOLATILITY METRICS
                          // =========================================

                          const dailyVolatility = getNumericValue(
                            componentData.daily_volatility,
                            componentData.daily_volatility_percent,
                          );

                          const annualizedVolatility = getNumericValue(
                            componentData.annualized_volatility,
                            componentData.annualized_volatility_percent,
                          );

                          const dailyReturnsCount = getNumericValue(
                            componentData.number_of_daily_returns,
                            componentData.daily_returns_count,
                          );

                          const closingPricesCount = getNumericValue(
                            componentData.number_of_closing_prices,
                            componentData.closing_prices_count,
                          );

                          // =========================================
                          // VOLATILITY WINDOWS
                          // =========================================

                          const volatilityWindows =
                            componentData.volatility_windows || {};

                          const volatilityWindowData = [
                            {
                              period: "20-Day",
                              value: getNumericValue(
                                volatilityWindows?.["20_day"]
                                  ?.annualized_volatility,
                              ),
                              status:
                                volatilityWindows?.["20_day"]?.status ||
                                "unavailable",
                              observations:
                                volatilityWindows?.["20_day"]?.observations ??
                                0,
                            },
                            {
                              period: "60-Day",
                              value: getNumericValue(
                                volatilityWindows?.["60_day"]
                                  ?.annualized_volatility,
                              ),
                              status:
                                volatilityWindows?.["60_day"]?.status ||
                                "unavailable",
                              observations:
                                volatilityWindows?.["60_day"]?.observations ??
                                0,
                            },
                            {
                              period: "1-Year",
                              value: getNumericValue(
                                volatilityWindows?.["1_year"]
                                  ?.annualized_volatility,
                              ),
                              status:
                                volatilityWindows?.["1_year"]?.status ||
                                "unavailable",
                              observations:
                                volatilityWindows?.["1_year"]?.observations ??
                                0,
                              requiredObservations:
                                volatilityWindows?.["1_year"]
                                  ?.required_observations ?? null,
                            },
                          ];

                          // =========================================
                          // BETA AND BENCHMARK
                          // =========================================

                          const betaValue = getNumericValue(componentData.beta);

                          const betaStatus = String(
                            componentData.beta_status || "unavailable",
                          ).toLowerCase();

                          const benchmarkData = componentData.benchmark || {};

                          const benchmarkTicker =
                            benchmarkData.benchmark_ticker || "N/A";

                          const matchedTradingDays = getNumericValue(
                            benchmarkData.matched_trading_days,
                          );

                          // =========================================
                          // RISK CLASSIFICATION
                          // =========================================

                          const volatilityRiskClassification =
                            componentData.risk_classification || {};

                          const volatilityRiskLevel =
                            volatilityRiskClassification.risk_level ||
                            "Unavailable";

                          // =========================================
                          // MAXIMUM DRAWDOWN METRICS
                          // =========================================

                          const maximumDrawdown = getNumericValue(
                            componentData.maximum_drawdown,
                            componentData.maximum_drawdown_percent,
                          );

                          const peakPrice = getNumericValue(
                            componentData.peak_price,
                          );
                          const troughPrice = getNumericValue(
                            componentData.trough_price,
                          );

                          const troughPercentage =
                            peakPrice !== null &&
                            troughPrice !== null &&
                            peakPrice > 0
                              ? Math.min(
                                  100,
                                  Math.max(0, (troughPrice / peakPrice) * 100),
                                )
                              : null;

                          const drawdownDifference =
                            peakPrice !== null && troughPrice !== null
                              ? Math.abs(peakPrice - troughPrice)
                              : null;

                          // =========================================
                          // FINANCIAL RISKS METRICS
                          // =========================================

                          const financialRiskItems = Array.isArray(
                            componentData.financial_risks,
                          )
                            ? componentData.financial_risks
                            : [];

                          const financialRiskCount =
                            getNumericValue(componentData.risk_count) ??
                            financialRiskItems.length;

                          const highRiskCount =
                            getNumericValue(componentData.high_risk_count) ?? 0;

                          const mediumRiskCount =
                            getNumericValue(componentData.medium_risk_count) ??
                            0;

                          const lowRiskCount =
                            getNumericValue(componentData.low_risk_count) ?? 0;

                          const totalSeverityCount =
                            highRiskCount + mediumRiskCount + lowRiskCount;

                          const highRiskWidth =
                            totalSeverityCount > 0
                              ? (highRiskCount / totalSeverityCount) * 100
                              : 0;

                          const mediumRiskWidth =
                            totalSeverityCount > 0
                              ? (mediumRiskCount / totalSeverityCount) * 100
                              : 0;

                          const lowRiskWidth =
                            totalSeverityCount > 0
                              ? (lowRiskCount / totalSeverityCount) * 100
                              : 0;

                          const financialMissingData = Array.isArray(
                            componentData.missing_data,
                          )
                            ? componentData.missing_data
                            : [];

                          const financialDataCompleteness =
                            componentData.data_completeness || "Unknown";

                          const financialInterpretation =
                            componentData.interpretation ||
                            "No financial risk interpretation was provided.";

                          // =========================================
                          // SHARED SEVERITY CLASS HELPER
                          // =========================================

                          const getSeverityClass = (severity) => {
                            const normalizedSeverity = String(
                              severity || "unknown",
                            ).toLowerCase();

                            if (normalizedSeverity === "high") return "high";
                            if (normalizedSeverity === "medium")
                              return "medium";
                            if (normalizedSeverity === "low") return "low";

                            return "unknown";
                          };

                          // =========================================
                          // SECTOR RISKS METRICS
                          // =========================================

                          const sectorRiskItems = Array.isArray(
                            componentData.sector_risks,
                          )
                            ? componentData.sector_risks
                            : Array.isArray(componentData.risks)
                              ? componentData.risks
                              : [];

                          const sectorName =
                            componentData.sector ||
                            componentData.sector_name ||
                            "Sector not specified";

                          const sectorRiskCount =
                            getNumericValue(componentData.risk_count) ??
                            sectorRiskItems.length;

                          const sectorHighRiskCount =
                            getNumericValue(componentData.high_risk_count) ??
                            sectorRiskItems.filter(
                              (risk) =>
                                String(risk?.severity || "").toLowerCase() ===
                                "high",
                            ).length;

                          const sectorMediumRiskCount =
                            getNumericValue(componentData.medium_risk_count) ??
                            sectorRiskItems.filter(
                              (risk) =>
                                String(risk?.severity || "").toLowerCase() ===
                                "medium",
                            ).length;

                          const sectorLowRiskCount =
                            getNumericValue(componentData.low_risk_count) ??
                            sectorRiskItems.filter(
                              (risk) =>
                                String(risk?.severity || "").toLowerCase() ===
                                "low",
                            ).length;

                          const sectorTotalSeverityCount =
                            sectorHighRiskCount +
                            sectorMediumRiskCount +
                            sectorLowRiskCount;

                          const sectorHighWidth =
                            sectorTotalSeverityCount > 0
                              ? (sectorHighRiskCount /
                                  sectorTotalSeverityCount) *
                                100
                              : 0;

                          const sectorMediumWidth =
                            sectorTotalSeverityCount > 0
                              ? (sectorMediumRiskCount /
                                  sectorTotalSeverityCount) *
                                100
                              : 0;

                          const sectorLowWidth =
                            sectorTotalSeverityCount > 0
                              ? (sectorLowRiskCount /
                                  sectorTotalSeverityCount) *
                                100
                              : 0;

                          const sectorSourceType =
                            componentData.source_type ||
                            componentData.source ||
                            "Not specified";

                          const sectorInterpretation =
                            componentData.interpretation ||
                            "Sector-related risk exposures should be evaluated in the context of the company's actual operations.";

                          // =========================================
                          // RENDER COMPONENT
                          // =========================================

                          return (
                            <div className="risk-component-card" key={key}>
                              <div className="risk-component-heading">
                                <h4>{componentTitle}</h4>

                                <span
                                  className={`risk-component-status ${componentStatus}`}
                                >
                                  {componentStatus.replaceAll("_", " ")}
                                </span>
                              </div>

                              {["completed", "success", "warning"].includes(
                                componentStatus,
                              ) ? (
                                <div className="risk-component-content">
                                  {/* =========================================
              HISTORICAL VOLATILITY VISUALIZATION
          ========================================= */}

                                  {isHistoricalVolatility && (
                                    <div className="historical-volatility-visual">
                                      <div className="risk-visual-header">
                                        <div>
                                          <span className="risk-visual-eyebrow">
                                            MARKET FLUCTUATION
                                          </span>

                                          <h5>Historical Volatility</h5>
                                        </div>

                                        <span className="risk-visual-unit">
                                          Annualized %
                                        </span>
                                      </div>

                                      {annualizedVolatility !== null ? (
                                        <>
                                          <div className="volatility-main-value">
                                            <strong>
                                              {annualizedVolatility.toFixed(2)}%
                                            </strong>

                                            <span>Annualized Volatility</span>
                                          </div>

                                          <div className="volatility-scale">
                                            <div className="volatility-scale-labels">
                                              <span>0%</span>
                                              <span>20%</span>
                                              <span>40%</span>
                                              <span>60%+</span>
                                            </div>

                                            <div
                                              className="volatility-track"
                                              role="img"
                                              aria-label={`Annualized volatility ${annualizedVolatility.toFixed(2)} percent`}
                                            >
                                              <div
                                                className="volatility-fill"
                                                style={{
                                                  width: `${Math.min(
                                                    100,
                                                    (Math.max(
                                                      0,
                                                      annualizedVolatility,
                                                    ) /
                                                      60) *
                                                      100,
                                                  )}%`,
                                                }}
                                              />
                                            </div>

                                            <p className="volatility-scale-note">
                                              Visual reference scale: 0–60%.
                                              Values above 60% extend to the end
                                              of the scale. This scale is for
                                              visualization, not a universal
                                              risk classification.
                                            </p>
                                          </div>
                                        </>
                                      ) : (
                                        <p className="risk-empty-message">
                                          Annualized volatility data is
                                          unavailable.
                                        </p>
                                      )}

                                      {/* =========================================
    VOLATILITY WINDOWS COMPARISON CHART
========================================= */}

                                      {/* =========================================
    BETA AND BENCHMARK VISUALIZATION
========================================= */}

                                      <div className="volatility-beta-section">
                                        <div className="risk-visual-subheading">
                                          <h6>Market Sensitivity</h6>
                                          <span>Benchmark Analysis</span>
                                        </div>

                                        <div className="volatility-beta-grid">
                                          <div className="volatility-beta-card">
                                            <span>Beta Coefficient</span>

                                            <strong>
                                              {betaStatus === "success" &&
                                              betaValue !== null
                                                ? betaValue.toFixed(2)
                                                : "N/A"}
                                            </strong>

                                            <small>
                                              {betaStatus === "success" &&
                                              betaValue !== null
                                                ? betaValue < 1
                                                  ? "Lower market sensitivity"
                                                  : betaValue > 1
                                                    ? "Higher market sensitivity"
                                                    : "Similar market sensitivity"
                                                : "Beta calculation unavailable"}
                                            </small>
                                          </div>

                                          <div className="volatility-beta-card">
                                            <span>Market Benchmark</span>

                                            <strong>{benchmarkTicker}</strong>

                                            <small>
                                              Reference market index
                                            </small>
                                          </div>

                                          <div className="volatility-beta-card">
                                            <span>Matched Trading Days</span>

                                            <strong>
                                              {matchedTradingDays ?? "N/A"}
                                            </strong>

                                            <small>
                                              Common stock and benchmark dates
                                            </small>
                                          </div>
                                        </div>
                                      </div>

                                      {/* =========================================
    VOLATILITY RISK CLASSIFICATION
========================================= */}

                                      <div className="volatility-classification">
                                        <span>
                                          Historical Volatility Risk
                                          Classification
                                        </span>

                                        <strong
                                          className={`volatility-risk-level ${String(
                                            volatilityRiskLevel,
                                          ).toLowerCase()}`}
                                        >
                                          {volatilityRiskLevel}
                                        </strong>

                                        <small>
                                          Based on annualized historical
                                          volatility.
                                        </small>
                                      </div>

                                      <div className="volatility-windows-section">
                                        <div className="risk-visual-subheading">
                                          <h6>
                                            Volatility Across Time Windows
                                          </h6>
                                          <span>Annualized (%)</span>
                                        </div>

                                        <div className="volatility-chart-container">
                                          <ResponsiveContainer
                                            width="100%"
                                            height={240}
                                          >
                                            <BarChart
                                              data={volatilityWindowData}
                                              margin={{
                                                top: 15,
                                                right: 15,
                                                left: 0,
                                                bottom: 5,
                                              }}
                                            >
                                              <CartesianGrid
                                                strokeDasharray="3 3"
                                                stroke="rgba(255,255,255,0.10)"
                                              />

                                              <XAxis
                                                dataKey="period"
                                                stroke="#a1a1aa"
                                                tick={{
                                                  fill: "#a1a1aa",
                                                  fontSize: 12,
                                                }}
                                              />

                                              <YAxis
                                                stroke="#a1a1aa"
                                                tick={{
                                                  fill: "#a1a1aa",
                                                  fontSize: 11,
                                                }}
                                                tickFormatter={(value) =>
                                                  `${value}%`
                                                }
                                              />

                                              <Tooltip
                                                formatter={(value) =>
                                                  value !== null &&
                                                  value !== undefined
                                                    ? [
                                                        `${Number(value).toFixed(2)}%`,
                                                        "Volatility",
                                                      ]
                                                    : [
                                                        "Insufficient data",
                                                        "Volatility",
                                                      ]
                                                }
                                                contentStyle={{
                                                  background: "#171717",
                                                  border:
                                                    "1px solid rgba(212,175,55,0.35)",
                                                  borderRadius: "8px",
                                                  color: "#ffffff",
                                                }}
                                              />

                                              <ReferenceLine
                                                y={15}
                                                stroke="#22c55e"
                                                strokeDasharray="5 5"
                                              />

                                              <ReferenceLine
                                                y={30}
                                                stroke="#f59e0b"
                                                strokeDasharray="5 5"
                                              />

                                              <Bar
                                                dataKey="value"
                                                name="Annualized Volatility"
                                                fill="#d4af37"
                                                radius={[5, 5, 0, 0]}
                                                maxBarSize={55}
                                              />
                                            </BarChart>
                                          </ResponsiveContainer>
                                        </div>

                                        <div className="volatility-window-details">
                                          {volatilityWindowData.map(
                                            (window) => (
                                              <div
                                                className="volatility-window-item"
                                                key={window.period}
                                              >
                                                <span>{window.period}</span>

                                                <strong>
                                                  {window.value !== null
                                                    ? `${window.value.toFixed(2)}%`
                                                    : "N/A"}
                                                </strong>

                                                <small>
                                                  {window.status === "success"
                                                    ? `${window.observations} observations`
                                                    : `Insufficient data${
                                                        window.requiredObservations
                                                          ? ` (${window.observations}/${window.requiredObservations})`
                                                          : ""
                                                      }`}
                                                </small>
                                              </div>
                                            ),
                                          )}
                                        </div>
                                      </div>

                                      <div className="volatility-stat-grid">
                                        <div className="volatility-stat-card">
                                          <span>Daily Volatility</span>

                                          <strong>
                                            {dailyVolatility !== null
                                              ? `${dailyVolatility.toFixed(2)}%`
                                              : "N/A"}
                                          </strong>
                                        </div>

                                        <div className="volatility-stat-card">
                                          <span>Closing Prices</span>

                                          <strong>
                                            {closingPricesCount ?? "N/A"}
                                          </strong>
                                        </div>

                                        <div className="volatility-stat-card">
                                          <span>Daily Returns</span>

                                          <strong>
                                            {dailyReturnsCount ?? "N/A"}
                                          </strong>
                                        </div>
                                      </div>
                                    </div>
                                  )}

                                  {/* =========================================
                                      EXPERIMENTAL ML VOLATILITY FORECAST
                                  ========================================= */}

                                  {isHistoricalVolatility &&
                                    volatilityForecast?.analysis_status ===
                                      "success" && (
                                      <div className="ml-volatility-forecast">
                                        <div className="risk-visual-header">
                                          <div>
                                            <span className="risk-visual-eyebrow">
                                              MACHINE LEARNING FORECAST
                                            </span>

                                            <h5>
                                              Experimental ML Volatility
                                              Forecast
                                            </h5>
                                          </div>

                                          <span className="risk-visual-unit">
                                            Annualized %
                                          </span>
                                        </div>

                                        <div className="ml-volatility-main">
                                          <div>
                                            <strong>
                                              {Number(
                                                volatilityForecast.predicted_annualized_volatility_percent,
                                              ).toFixed(2)}
                                              %
                                            </strong>
                                            <span>
                                              Predicted Annualized Volatility
                                            </span>
                                          </div>

                                          <div>
                                            <strong>
                                              {Number(
                                                volatilityForecast.historical_20d_volatility_percent,
                                              ).toFixed(2)}
                                              %
                                            </strong>
                                            <span>
                                              Historical 20-Day Volatility
                                            </span>
                                          </div>
                                        </div>

                                        <div className="ml-volatility-details">
                                          <div>
                                            <span>Model</span>
                                            <strong>
                                              {volatilityForecast.model_name}
                                            </strong>
                                          </div>

                                          <div>
                                            <span>Forecast Horizon</span>
                                            <strong>
                                              {
                                                volatilityForecast.forecast_horizon_trading_sessions
                                              }{" "}
                                              Trading Sessions
                                            </strong>
                                          </div>

                                          <div>
                                            <span>Feature Date</span>
                                            <strong>
                                              {volatilityForecast.feature_date}
                                            </strong>
                                          </div>
                                        </div>

                                        {/* =========================================
    HISTORICAL + ILLUSTRATIVE FORECAST CHART
========================================= */}

                                        <div className="ml-volatility-chart">
                                          <div className="ml-volatility-chart-heading">
                                            <div>
                                              <strong>
                                                20-Session Volatility Outlook
                                              </strong>
                                              <p>
                                                Historical volatility and
                                                illustrative future projection
                                              </p>
                                            </div>
                                          </div>

                                          {illustrativeVolatilityData.length >
                                          0 ? (
                                            <ResponsiveContainer
                                              width="100%"
                                              height={320}
                                            >
                                              <LineChart
                                                data={
                                                  illustrativeVolatilityData
                                                }
                                                margin={{
                                                  top: 15,
                                                  right: 20,
                                                  left: 10,
                                                  bottom: 10,
                                                }}
                                              >
                                                <CartesianGrid
                                                  strokeDasharray="3 3"
                                                  stroke="#343434"
                                                />

                                                <XAxis
                                                  dataKey="date"
                                                  tick={{
                                                    fill: "#a1a1aa",
                                                    fontSize: 10,
                                                  }}
                                                  minTickGap={35}
                                                />

                                                <YAxis
                                                  domain={["auto", "auto"]}
                                                  tick={{
                                                    fill: "#a1a1aa",
                                                    fontSize: 11,
                                                  }}
                                                  tickFormatter={(value) =>
                                                    `${formatNumber(value)}%`
                                                  }
                                                />

                                                <Tooltip
                                                  contentStyle={{
                                                    background: "#171717",
                                                    border: "1px solid #444",
                                                    borderRadius: "8px",
                                                  }}
                                                  labelStyle={{
                                                    color: "#ffffff",
                                                  }}
                                                  formatter={(value, name) => [
                                                    `${formatNumber(value)}%`,
                                                    name,
                                                  ]}
                                                />

                                                <Legend />

                                                <ReferenceLine
                                                  x={
                                                    illustrativeVolatilityData.find(
                                                      (item) =>
                                                        item.forecast_session ===
                                                        1,
                                                    )?.date
                                                  }
                                                  stroke="#f59e0b"
                                                  strokeDasharray="6 4"
                                                  strokeWidth={2}
                                                  label={{
                                                    value: "FORECAST START",
                                                    fill: "#f59e0b",
                                                    fontSize: 10,
                                                    position: "insideTopRight",
                                                  }}
                                                />

                                                <Line
                                                  type="monotone"
                                                  dataKey="historical_volatility"
                                                  name="Historical 20-Day Volatility"
                                                  stroke="#d8b45a"
                                                  strokeWidth={2}
                                                  dot={false}
                                                  connectNulls={false}
                                                />

                                                <Line
                                                  type="monotone"
                                                  dataKey="projected_volatility"
                                                  name="Illustrative Projection"
                                                  stroke="#60a5fa"
                                                  strokeWidth={2.5}
                                                  strokeDasharray="7 4"
                                                  dot={false}
                                                  activeDot={{ r: 5 }}
                                                  connectNulls={false}
                                                />
                                              </LineChart>
                                            </ResponsiveContainer>
                                          ) : (
                                            <p className="prediction-empty-message">
                                              Volatility projection is
                                              unavailable.
                                            </p>
                                          )}
                                        </div>

                                        <div className="ml-volatility-projection-note">
                                          <strong>
                                            Illustrative Projection — Not Daily
                                            ML Predictions
                                          </strong>
                                          <p>
                                            The projected line interpolates
                                            between the latest historical
                                            volatility and the existing
                                            20-session ML forecast. Intermediate
                                            values are illustrative and are not
                                            independently predicted by the
                                            machine-learning model.
                                          </p>
                                        </div>

                                        <div className="ml-volatility-warning">
                                          <strong>
                                            Experimental Model — Use With
                                            Caution
                                          </strong>

                                          <p>
                                            This forecast is an estimate, not a
                                            guaranteed outcome. The model may
                                            underestimate volatility during
                                            high-volatility market conditions.
                                            It estimates annualized realized
                                            volatility, not future stock-price
                                            returns.
                                          </p>
                                        </div>
                                      </div>
                                    )}

                                  {/* =========================================
                                      MAXIMUM DRAWDOWN VISUALIZATION
                                  ========================================= */}

                                  {isMaximumDrawdown && (
                                    <div className="maximum-drawdown-visual">
                                      <div className="risk-visual-header">
                                        <div>
                                          <span className="risk-visual-eyebrow">
                                            DOWNSIDE RISK
                                          </span>

                                          <h5>Maximum Drawdown</h5>
                                        </div>

                                        <span className="drawdown-indicator">
                                          Historical decline
                                        </span>
                                      </div>

                                      {maximumDrawdown !== null ? (
                                        <div className="drawdown-main-value">
                                          <strong>
                                            {maximumDrawdown > 0 ? "-" : ""}
                                            {Math.abs(maximumDrawdown).toFixed(
                                              2,
                                            )}
                                            %
                                          </strong>

                                          <span>
                                            Maximum peak-to-trough decline
                                          </span>
                                        </div>
                                      ) : (
                                        <p className="risk-empty-message">
                                          Maximum drawdown data is unavailable.
                                        </p>
                                      )}

                                      {peakPrice !== null &&
                                        troughPrice !== null &&
                                        troughPercentage !== null && (
                                          <div className="drawdown-comparison">
                                            <div className="drawdown-price-point peak">
                                              <span className="drawdown-point-dot" />

                                              <div>
                                                <span>Peak Price</span>

                                                <strong>
                                                  {peakPrice.toFixed(2)}
                                                </strong>
                                              </div>
                                            </div>

                                            <div className="drawdown-connector">
                                              <div className="drawdown-connector-line" />

                                              <span>
                                                {drawdownDifference.toFixed(2)}{" "}
                                                price difference
                                              </span>
                                            </div>

                                            <div className="drawdown-price-point trough">
                                              <span className="drawdown-point-dot" />

                                              <div>
                                                <span>Trough Price</span>

                                                <strong>
                                                  {troughPrice.toFixed(2)}
                                                </strong>
                                              </div>
                                            </div>

                                            <div className="drawdown-bar-section">
                                              <div className="drawdown-bar-labels">
                                                <span>Peak: 100%</span>

                                                <span>
                                                  Trough:{" "}
                                                  {troughPercentage.toFixed(2)}%
                                                </span>
                                              </div>

                                              <div className="drawdown-bar-track">
                                                <div
                                                  className="drawdown-bar-fill"
                                                  style={{
                                                    width: `${troughPercentage}%`,
                                                  }}
                                                />
                                              </div>

                                              <p className="drawdown-scale-note">
                                                Price comparison normalized to
                                                the historical peak price. This
                                                is not a full historical price
                                                chart.
                                              </p>
                                            </div>
                                          </div>
                                        )}

                                      <div className="drawdown-sample-info">
                                        <div>
                                          <span>Closing Prices Analyzed</span>

                                          <strong>
                                            {closingPricesCount ?? "N/A"}
                                          </strong>
                                        </div>
                                      </div>
                                    </div>
                                  )}

                                  {/* =========================================
                                      ONE-YEAR PROFIT AND LOSS ANALYSIS
                                  ========================================= */}



                                  {/* =========================================
              FINANCIAL RISKS VISUALIZATION
          ========================================= */}

                                  {isFinancialRisks && (
                                    <div className="financial-risk-visual">
                                      <div className="risk-visual-header">
                                        <div>
                                          <span className="risk-visual-eyebrow">
                                            FINANCIAL HEALTH MONITORING
                                          </span>

                                          <h5>Financial Risk Assessment</h5>
                                        </div>

                                        <span
                                          className={`financial-completeness-badge ${
                                            String(
                                              financialDataCompleteness,
                                            ).toLowerCase() === "complete"
                                              ? "complete"
                                              : "incomplete"
                                          }`}
                                        >
                                          {financialDataCompleteness} Data
                                        </span>
                                      </div>

                                      {/* Risk overview */}

                                      <div className="financial-risk-overview">
                                        <div className="financial-risk-total">
                                          <span>IDENTIFIED RISKS</span>

                                          <strong>{financialRiskCount}</strong>

                                          <small>
                                            Financial warning indicators
                                          </small>
                                        </div>

                                        <div className="financial-risk-overview-divider" />

                                        <div className="financial-risk-severity">
                                          <span>SEVERITY DISTRIBUTION</span>

                                          <div className="financial-severity-counts">
                                            <div>
                                              <strong className="severity-high-text">
                                                {highRiskCount}
                                              </strong>
                                              <span>High</span>
                                            </div>

                                            <div>
                                              <strong className="severity-medium-text">
                                                {mediumRiskCount}
                                              </strong>
                                              <span>Medium</span>
                                            </div>

                                            <div>
                                              <strong className="severity-low-text">
                                                {lowRiskCount}
                                              </strong>
                                              <span>Low</span>
                                            </div>
                                          </div>
                                        </div>
                                      </div>

                                      {/* Severity distribution bar */}

                                      <div className="financial-severity-section">
                                        <div className="financial-severity-bar">
                                          {highRiskWidth > 0 && (
                                            <div
                                              className="financial-severity-segment high"
                                              style={{
                                                width: `${highRiskWidth}%`,
                                              }}
                                            />
                                          )}

                                          {mediumRiskWidth > 0 && (
                                            <div
                                              className="financial-severity-segment medium"
                                              style={{
                                                width: `${mediumRiskWidth}%`,
                                              }}
                                            />
                                          )}

                                          {lowRiskWidth > 0 && (
                                            <div
                                              className="financial-severity-segment low"
                                              style={{
                                                width: `${lowRiskWidth}%`,
                                              }}
                                            />
                                          )}
                                        </div>

                                        {totalSeverityCount === 0 && (
                                          <p className="financial-no-severity">
                                            No severity classifications are
                                            available.
                                          </p>
                                        )}
                                      </div>

                                      {/* Individual financial risks */}

                                      <div className="financial-risk-list">
                                        <div className="financial-risk-list-heading">
                                          <h6>
                                            Identified Financial Indicators
                                          </h6>

                                          <span>
                                            {financialRiskItems.length}{" "}
                                            {financialRiskItems.length === 1
                                              ? "indicator"
                                              : "indicators"}
                                          </span>
                                        </div>

                                        {financialRiskItems.length > 0 ? (
                                          financialRiskItems.map(
                                            (risk, index) => {
                                              const severityClass =
                                                getSeverityClass(
                                                  risk?.severity,
                                                );

                                              const latestValue =
                                                getNumericValue(
                                                  risk?.latest_value,
                                                );

                                              const previousValue =
                                                getNumericValue(
                                                  risk?.previous_value,
                                                );

                                              const valueDifference =
                                                latestValue !== null &&
                                                previousValue !== null
                                                  ? latestValue - previousValue
                                                  : null;

                                              return (
                                                <div
                                                  className="financial-risk-item"
                                                  key={`${risk?.category || "risk"}-${index}`}
                                                >
                                                  <div className="financial-risk-item-heading">
                                                    <div>
                                                      <span className="financial-risk-item-label">
                                                        RISK CATEGORY
                                                      </span>

                                                      <h6>
                                                        {risk?.category ||
                                                          "Unclassified Risk"}
                                                      </h6>
                                                    </div>

                                                    <span
                                                      className={`financial-severity-badge ${severityClass}`}
                                                    >
                                                      {risk?.severity ||
                                                        "Unknown"}
                                                    </span>
                                                  </div>

                                                  {risk?.message && (
                                                    <p className="financial-risk-message">
                                                      {risk.message}
                                                    </p>
                                                  )}

                                                  <div className="financial-value-comparison">
                                                    <div className="financial-value-card">
                                                      <span>
                                                        Previous Value
                                                      </span>

                                                      <strong>
                                                        {previousValue !== null
                                                          ? previousValue.toFixed(
                                                              2,
                                                            )
                                                          : "N/A"}
                                                      </strong>
                                                    </div>

                                                    <div className="financial-value-change">
                                                      <span>Change</span>

                                                      <strong
                                                        className={
                                                          valueDifference ===
                                                          null
                                                            ? ""
                                                            : valueDifference >
                                                                0
                                                              ? "value-increased"
                                                              : valueDifference <
                                                                  0
                                                                ? "value-decreased"
                                                                : "value-unchanged"
                                                        }
                                                      >
                                                        {valueDifference !==
                                                        null
                                                          ? `${
                                                              valueDifference >
                                                              0
                                                                ? "+"
                                                                : ""
                                                            }${valueDifference.toFixed(2)}`
                                                          : "N/A"}
                                                      </strong>
                                                    </div>

                                                    <div className="financial-value-card latest">
                                                      <span>Latest Value</span>

                                                      <strong>
                                                        {latestValue !== null
                                                          ? latestValue.toFixed(
                                                              2,
                                                            )
                                                          : "N/A"}
                                                      </strong>
                                                    </div>
                                                  </div>
                                                </div>
                                              );
                                            },
                                          )
                                        ) : (
                                          <p className="risk-empty-message">
                                            No individual financial risk
                                            indicators were returned.
                                          </p>
                                        )}
                                      </div>

                                      {/* Interpretation */}

                                      <div className="financial-interpretation">
                                        <div className="financial-interpretation-icon">
                                          !
                                        </div>

                                        <div>
                                          <h6>Risk Interpretation</h6>

                                          <p>{financialInterpretation}</p>
                                        </div>
                                      </div>

                                      {/* Data quality */}

                                      <div className="financial-data-footer">
                                        <div className="financial-data-item">
                                          <span>Data Completeness</span>

                                          <strong>
                                            {financialDataCompleteness}
                                          </strong>
                                        </div>

                                        <div className="financial-data-item">
                                          <span>Missing Data Records</span>

                                          <strong>
                                            {financialMissingData.length === 0
                                              ? "None"
                                              : financialMissingData.length}
                                          </strong>
                                        </div>

                                        <div className="financial-data-item">
                                          <span>Analysis Status</span>

                                          <strong>
                                            {String(
                                              componentData.analysis_status ||
                                                componentStatus,
                                            ).replaceAll("_", " ")}
                                          </strong>
                                        </div>
                                      </div>

                                      {financialMissingData.length > 0 && (
                                        <div className="financial-missing-data">
                                          <h6>Missing Data Details</h6>

                                          <ul>
                                            {financialMissingData.map(
                                              (item, index) => (
                                                <li key={index}>
                                                  {typeof item === "string"
                                                    ? item
                                                    : JSON.stringify(item)}
                                                </li>
                                              ),
                                            )}
                                          </ul>
                                        </div>
                                      )}
                                    </div>
                                  )}

                                  {/* =========================================
              SECTOR RISKS VISUALIZATION
          ========================================= */}

                                  {isSectorRisks && (
                                    <div className="sector-risk-visual">
                                      <div className="risk-visual-header">
                                        <div>
                                          <span className="risk-visual-eyebrow">
                                            INDUSTRY EXPOSURE MONITORING
                                          </span>

                                          <h5>Sector Risk Assessment</h5>
                                        </div>

                                        <span className="sector-source-badge">
                                          Sector Analysis
                                        </span>
                                      </div>

                                      {/* Sector identification */}

                                      <div className="sector-identity-card">
                                        <span>ANALYZED SECTOR</span>

                                        <h6>{sectorName}</h6>

                                        <p>
                                          Potential industry-wide risks
                                          associated with this business sector.
                                        </p>
                                      </div>

                                      {/* Risk overview */}

                                      <div className="sector-risk-overview">
                                        <div className="sector-risk-total">
                                          <span>IDENTIFIED RISKS</span>

                                          <strong>{sectorRiskCount}</strong>

                                          <small>
                                            Potential sector exposures
                                          </small>
                                        </div>

                                        <div className="sector-risk-severity">
                                          <span>SEVERITY DISTRIBUTION</span>

                                          <div className="sector-severity-counts">
                                            <div>
                                              <strong className="severity-high-text">
                                                {sectorHighRiskCount}
                                              </strong>

                                              <span>High</span>
                                            </div>

                                            <div>
                                              <strong className="severity-medium-text">
                                                {sectorMediumRiskCount}
                                              </strong>

                                              <span>Medium</span>
                                            </div>

                                            <div>
                                              <strong className="severity-low-text">
                                                {sectorLowRiskCount}
                                              </strong>

                                              <span>Low</span>
                                            </div>
                                          </div>
                                        </div>
                                      </div>

                                      {/* Severity distribution */}

                                      <div className="sector-severity-section">
                                        <div className="sector-severity-bar">
                                          {sectorHighWidth > 0 && (
                                            <div
                                              className="sector-severity-segment high"
                                              style={{
                                                width: `${sectorHighWidth}%`,
                                              }}
                                            />
                                          )}

                                          {sectorMediumWidth > 0 && (
                                            <div
                                              className="sector-severity-segment medium"
                                              style={{
                                                width: `${sectorMediumWidth}%`,
                                              }}
                                            />
                                          )}

                                          {sectorLowWidth > 0 && (
                                            <div
                                              className="sector-severity-segment low"
                                              style={{
                                                width: `${sectorLowWidth}%`,
                                              }}
                                            />
                                          )}
                                        </div>

                                        {sectorTotalSeverityCount === 0 && (
                                          <p className="risk-empty-message">
                                            No severity distribution is
                                            available.
                                          </p>
                                        )}
                                      </div>

                                      {/* Individual sector risks */}

                                      <div className="sector-risk-list">
                                        <div className="sector-risk-list-heading">
                                          <h6>Identified Sector Exposures</h6>

                                          <span>
                                            {sectorRiskItems.length}{" "}
                                            {sectorRiskItems.length === 1
                                              ? "risk"
                                              : "risks"}
                                          </span>
                                        </div>

                                        {sectorRiskItems.length > 0 ? (
                                          sectorRiskItems.map((risk, index) => {
                                            const severityClass =
                                              getSeverityClass(risk?.severity);

                                            const riskName =
                                              risk?.risk ||
                                              risk?.category ||
                                              risk?.name ||
                                              "Unclassified Sector Risk";

                                            const riskDescription =
                                              risk?.description ||
                                              risk?.message ||
                                              "No description available.";

                                            return (
                                              <div
                                                className="sector-risk-item"
                                                key={`${riskName}-${index}`}
                                              >
                                                <div className="sector-risk-item-heading">
                                                  <div className="sector-risk-item-title">
                                                    <span>
                                                      SECTOR RISK{" "}
                                                      {String(
                                                        index + 1,
                                                      ).padStart(2, "0")}
                                                    </span>

                                                    <h6>{riskName}</h6>
                                                  </div>

                                                  <span
                                                    className={`financial-severity-badge ${severityClass}`}
                                                  >
                                                    {risk?.severity ||
                                                      "Unknown"}
                                                  </span>
                                                </div>

                                                <p className="sector-risk-description">
                                                  {riskDescription}
                                                </p>
                                              </div>
                                            );
                                          })
                                        ) : (
                                          <p className="risk-empty-message">
                                            No individual sector risks were
                                            returned.
                                          </p>
                                        )}
                                      </div>

                                      {/* Interpretation */}

                                      <div className="financial-interpretation">
                                        <div className="financial-interpretation-icon">
                                          !
                                        </div>

                                        <div>
                                          <h6>Sector Risk Interpretation</h6>

                                          <p>{sectorInterpretation}</p>
                                        </div>
                                      </div>

                                      {/* Source and status */}

                                      <div className="sector-risk-footer">
                                        <div>
                                          <span>Source Type</span>

                                          <strong>{sectorSourceType}</strong>
                                        </div>

                                        <div>
                                          <span>Risk Assessment</span>

                                          <strong>
                                            {String(
                                              componentData.analysis_status ||
                                                componentStatus,
                                            ).replaceAll("_", " ")}
                                          </strong>
                                        </div>
                                      </div>
                                    </div>
                                  )}

                                  {/* =========================================
              AGENT CONFLICTS VISUALIZATION
          ========================================= */}

                                  {isAgentConflicts && (
                                    <div className="agent-conflict-visual">
                                      {/* HEADER */}

                                      <div className="agent-conflict-header">
                                        <div>
                                          <span className="agent-conflict-eyebrow">
                                            MULTI-AGENT CONSISTENCY
                                          </span>

                                          <h4>Agent Conflict Analysis</h4>

                                          <p>
                                            Examines disagreements between
                                            technical, fundamental and
                                            prediction agents.
                                          </p>
                                        </div>

                                        <span
                                          className={`agent-conflict-status ${
                                            conflictDetected
                                              ? "has-conflict"
                                              : "no-conflict"
                                          }`}
                                        >
                                          {conflictDetected
                                            ? `${conflictCount} Conflict${
                                                conflictCount === 1 ? "" : "s"
                                              } Detected`
                                            : "No Conflicts"}
                                        </span>
                                      </div>

                                      {/* SUMMARY */}

                                      <div className="agent-conflict-summary">
                                        <div className="agent-conflict-summary-card">
                                          <span>Total Conflicts</span>
                                          <strong>{conflictCount}</strong>
                                        </div>

                                        <div className="agent-conflict-summary-card">
                                          <span>Technical Direction</span>

                                          <strong>
                                            {String(technicalDirection)
                                              .replaceAll("_", " ")
                                              .toUpperCase()}
                                          </strong>
                                        </div>

                                        <div className="agent-conflict-summary-card">
                                          <span>Prediction Direction</span>

                                          <strong>
                                            {String(predictionDirection)
                                              .replaceAll("_", " ")
                                              .toUpperCase()}
                                          </strong>
                                        </div>
                                      </div>

                                      {/* CONFLICT DETAILS */}

                                      {detectedConflicts.length > 0 && (
                                        <div className="agent-conflict-details">
                                          <div className="agent-conflict-section-heading">
                                            <h5>Detected Disagreements</h5>

                                            <span>
                                              {detectedConflicts.length}{" "}
                                              identified
                                            </span>
                                          </div>

                                          {detectedConflicts.map(
                                            (conflict, index) => {
                                              const severity = String(
                                                conflict?.severity || "unknown",
                                              ).toLowerCase();

                                              const conflictType = String(
                                                conflict?.conflict_type ||
                                                  "Agent disagreement",
                                              )
                                                .replaceAll("_", " ")
                                                .replace(/\b\w/g, (char) =>
                                                  char.toUpperCase(),
                                                );

                                              return (
                                                <div
                                                  className="agent-conflict-card"
                                                  key={`${conflict?.conflict_type || "conflict"}-${index}`}
                                                >
                                                  <div className="agent-conflict-card-top">
                                                    <span className="agent-conflict-type">
                                                      {conflictType}
                                                    </span>

                                                    <span
                                                      className={`conflict-severity severity-${severity}`}
                                                    >
                                                      {severity.toUpperCase()}{" "}
                                                      SEVERITY
                                                    </span>
                                                  </div>

                                                  <div className="agent-conflict-comparison">
                                                    <div className="agent-conflict-agent">
                                                      <span>
                                                        Technical Finding
                                                      </span>

                                                      <strong>
                                                        {conflict?.technical_finding ||
                                                          "Unavailable"}
                                                      </strong>
                                                    </div>

                                                    <div className="agent-conflict-versus">
                                                      VS
                                                    </div>

                                                    <div className="agent-conflict-agent">
                                                      <span>
                                                        Prediction Finding
                                                      </span>

                                                      <strong>
                                                        {conflict?.prediction_finding ||
                                                          "Unavailable"}
                                                      </strong>
                                                    </div>
                                                  </div>

                                                  {conflict?.explanation && (
                                                    <div className="agent-conflict-explanation">
                                                      <span>
                                                        Why this conflict
                                                        matters
                                                      </span>

                                                      <p>
                                                        {conflict.explanation}
                                                      </p>
                                                    </div>
                                                  )}
                                                </div>
                                              );
                                            },
                                          )}
                                        </div>
                                      )}

                                      {/* TECHNICAL VS FUNDAMENTAL */}

                                      <div className="agent-alignment-section">
                                        <div className="agent-conflict-section-heading">
                                          <h5>
                                            Technical vs. Fundamental Alignment
                                          </h5>

                                          <span
                                            className={
                                              technicalFundamental.conflict_detected
                                                ? "alignment-conflict"
                                                : "alignment-positive"
                                            }
                                          >
                                            {technicalFundamental.conflict_detected
                                              ? "Disagreement"
                                              : "Broadly Aligned"}
                                          </span>
                                        </div>

                                        <div className="agent-alignment-grid">
                                          <div className="agent-alignment-item">
                                            <span>Technical Direction</span>

                                            <strong>
                                              {String(
                                                technicalFundamental.technical_direction ||
                                                  "Unavailable",
                                              )
                                                .replaceAll("_", " ")
                                                .toUpperCase()}
                                            </strong>
                                          </div>

                                          <div className="agent-alignment-item">
                                            <span>Fundamental Direction</span>

                                            <strong>
                                              {String(fundamentalDirection)
                                                .replaceAll("_", " ")
                                                .toUpperCase()}
                                            </strong>
                                          </div>
                                        </div>

                                        {Array.isArray(
                                          technicalFundamental.observations,
                                        ) &&
                                          technicalFundamental.observations
                                            .length > 0 && (
                                            <ul className="agent-conflict-observations">
                                              {technicalFundamental.observations.map(
                                                (item, index) => (
                                                  <li key={index}>{item}</li>
                                                ),
                                              )}
                                            </ul>
                                          )}

                                        {/* FUNDAMENTAL FINDINGS */}

                                        {technicalFundamental.fundamental_findings && (
                                          <div className="agent-fundamental-findings">
                                            <div>
                                              <span>Positive Findings</span>

                                              <strong>
                                                {technicalFundamental
                                                  .fundamental_findings
                                                  .positive_finding_count ?? 0}
                                              </strong>
                                            </div>

                                            <div>
                                              <span>Negative Findings</span>

                                              <strong>
                                                {technicalFundamental
                                                  .fundamental_findings
                                                  .negative_finding_count ?? 0}
                                              </strong>
                                            </div>
                                          </div>
                                        )}
                                      </div>

                                      {/* PREDICTION MODEL RELIABILITY */}

                                      <div className="agent-reliability-section">
                                        <div className="agent-conflict-section-heading">
                                          <h5>Prediction Model Performance</h5>

                                          <span
                                            className={
                                              predictionBeatsBaseline === true
                                                ? "reliability-good"
                                                : predictionBeatsBaseline ===
                                                    false
                                                  ? "reliability-warning"
                                                  : "reliability-unknown"
                                            }
                                          >
                                            {predictionBeatsBaseline === true
                                              ? "Baseline Improvement"
                                              : predictionBeatsBaseline ===
                                                  false
                                                ? "Limited Reliability"
                                                : "Not Available"}
                                          </span>
                                        </div>

                                        <p>
                                          {predictionBeatsBaseline === false
                                            ? "The prediction model did not outperform all three baselines on both MAE and RMSE. Its forecast should therefore be interpreted cautiously."
                                            : predictionBeatsBaseline === true
                                              ? "The prediction model outperformed the required baselines according to the backend evaluation."
                                              : "Historical baseline comparison is unavailable."}
                                        </p>

                                        {Array.isArray(
                                          technicalPrediction.observations,
                                        ) &&
                                          technicalPrediction.observations
                                            .length > 0 && (
                                            <ul className="agent-conflict-observations">
                                              {technicalPrediction.observations.map(
                                                (item, index) => (
                                                  <li key={index}>{item}</li>
                                                ),
                                              )}
                                            </ul>
                                          )}
                                      </div>

                                      {/* GENERAL OBSERVATIONS */}

                                      {agentObservations.length > 0 && (
                                        <div className="agent-general-observations">
                                          <h5>Overall Observations</h5>

                                          <ul>
                                            {agentObservations.map(
                                              (item, index) => (
                                                <li key={index}>{item}</li>
                                              ),
                                            )}
                                          </ul>
                                        </div>
                                      )}

                                      {/* MISSING DATA */}

                                      {agentMissingData.length > 0 && (
                                        <div className="agent-conflict-missing">
                                          <strong>Missing Data</strong>

                                          <ul>
                                            {agentMissingData.map(
                                              (item, index) => (
                                                <li key={index}>
                                                  {typeof item === "string"
                                                    ? item
                                                    : JSON.stringify(item)}
                                                </li>
                                              ),
                                            )}
                                          </ul>
                                        </div>
                                      )}

                                      {/* FOOTER */}

                                      <div className="agent-conflict-footer">
                                        <span>
                                          Analysis Status:{" "}
                                          {String(
                                            agentConflictData.analysis_status ||
                                              agentConflictData.service_status ||
                                              "unavailable",
                                          ).toUpperCase()}
                                        </span>

                                        <span>
                                          Conflict detection is an analytical
                                          comparison, not a prediction of market
                                          certainty.
                                        </span>
                                      </div>
                                    </div>
                                  )}

                                  {isDataQuality && (
                                    <div className="data-quality-visual">
                                      {/* HEADER */}
                                      <div className="data-quality-header">
                                        <div>
                                          <span className="data-quality-eyebrow">
                                            DATA INTEGRITY MONITOR
                                          </span>

                                          <h5>Data Quality Assessment</h5>

                                          <p>
                                            Evaluation of data completeness,
                                            reliability, freshness and
                                            identified quality issues.
                                          </p>
                                        </div>

                                        <span
                                          className={`data-quality-status ${dataQualityStatus}`}
                                        >
                                          {dataQualityStatus.replace(/_/g, " ")}
                                        </span>
                                      </div>

                                      {/* SUMMARY CARDS */}
                                      <div className="data-quality-summary">
                                        <div className="data-quality-stat">
                                          <span>Total Issues</span>
                                          <strong>{totalQualityIssues}</strong>
                                          <small>
                                            Identified quality issues
                                          </small>
                                        </div>

                                        <div className="data-quality-stat high">
                                          <span>High Severity</span>
                                          <strong>{highQualityIssues}</strong>
                                          <small>
                                            Critical quality concerns
                                          </small>
                                        </div>

                                        <div className="data-quality-stat medium">
                                          <span>Medium Severity</span>
                                          <strong>{mediumQualityIssues}</strong>
                                          <small>
                                            Moderate reliability concerns
                                          </small>
                                        </div>

                                        <div className="data-quality-stat low">
                                          <span>Low Severity</span>
                                          <strong>{lowQualityIssues}</strong>
                                          <small>Minor quality concerns</small>
                                        </div>
                                      </div>

                                      {/* SEVERITY DISTRIBUTION */}
                                      <div className="data-quality-section">
                                        <div className="data-quality-section-heading">
                                          <h6>Issue Severity Distribution</h6>

                                          <span>
                                            {totalQualityIssues} total
                                          </span>
                                        </div>

                                        <div className="data-quality-severity-bar">
                                          {totalQualityIssues > 0 && (
                                            <>
                                              {highQualityIssues > 0 && (
                                                <div
                                                  className="severity-segment high"
                                                  style={{
                                                    width: `${(highQualityIssues / totalQualityIssues) * 100}%`,
                                                  }}
                                                />
                                              )}

                                              {mediumQualityIssues > 0 && (
                                                <div
                                                  className="severity-segment medium"
                                                  style={{
                                                    width: `${(mediumQualityIssues / totalQualityIssues) * 100}%`,
                                                  }}
                                                />
                                              )}

                                              {lowQualityIssues > 0 && (
                                                <div
                                                  className="severity-segment low"
                                                  style={{
                                                    width: `${(lowQualityIssues / totalQualityIssues) * 100}%`,
                                                  }}
                                                />
                                              )}
                                            </>
                                          )}
                                        </div>

                                        <div className="data-quality-legend">
                                          <span>
                                            <i className="legend-dot high" />
                                            High ({highQualityIssues})
                                          </span>

                                          <span>
                                            <i className="legend-dot medium" />
                                            Medium ({mediumQualityIssues})
                                          </span>

                                          <span>
                                            <i className="legend-dot low" />
                                            Low ({lowQualityIssues})
                                          </span>
                                        </div>
                                      </div>

                                      {/* INDIVIDUAL ISSUES */}
                                      <div className="data-quality-section">
                                        <div className="data-quality-section-heading">
                                          <h6>Identified Quality Issues</h6>

                                          <span>
                                            {dataQualityIssues.length} records
                                          </span>
                                        </div>

                                        {dataQualityIssues.length > 0 ? (
                                          <div className="data-quality-issues">
                                            {dataQualityIssues.map(
                                              (issue, index) => {
                                                const severityClass =
                                                  getDataQualitySeverityClass(
                                                    issue.severity,
                                                  );

                                                return (
                                                  <div
                                                    className={`data-quality-issue ${severityClass}`}
                                                    key={`${issue.category || "issue"}-${index}`}
                                                  >
                                                    <div className="data-quality-issue-top">
                                                      <span className="data-quality-category">
                                                        {String(
                                                          issue.category ||
                                                            "General",
                                                        ).replace(/_/g, " ")}
                                                      </span>

                                                      <span
                                                        className={`data-quality-severity ${severityClass}`}
                                                      >
                                                        {issue.severity ||
                                                          "Unknown"}
                                                      </span>
                                                    </div>

                                                    <p>
                                                      {issue.message ||
                                                        "No issue description available."}
                                                    </p>
                                                  </div>
                                                );
                                              },
                                            )}
                                          </div>
                                        ) : (
                                          <div className="data-quality-empty">
                                            No quality issues were reported.
                                          </div>
                                        )}
                                      </div>

                                      {/* COMPLETENESS */}
                                      <div className="data-quality-section">
                                        <div className="data-quality-section-heading">
                                          <h6>Data Completeness</h6>
                                        </div>

                                        <div className="data-quality-completeness">
                                          <div className="completeness-item">
                                            <div>
                                              <span>Missing Sections</span>
                                              <strong>
                                                {missingSections.length}
                                              </strong>
                                            </div>

                                            {missingSections.length > 0 ? (
                                              <ul>
                                                {missingSections.map(
                                                  (section, index) => (
                                                    <li
                                                      key={`${section}-${index}`}
                                                    >
                                                      {String(section).replace(
                                                        /_/g,
                                                        " ",
                                                      )}
                                                    </li>
                                                  ),
                                                )}
                                              </ul>
                                            ) : (
                                              <p>
                                                No missing sections reported.
                                              </p>
                                            )}
                                          </div>

                                          <div className="completeness-item">
                                            <div>
                                              <span>Outdated Sections</span>
                                              <strong>
                                                {outdatedSections.length}
                                              </strong>
                                            </div>

                                            {outdatedSections.length > 0 ? (
                                              <ul>
                                                {outdatedSections.map(
                                                  (section, index) => (
                                                    <li
                                                      key={`${section}-${index}`}
                                                    >
                                                      {String(section).replace(
                                                        /_/g,
                                                        " ",
                                                      )}
                                                    </li>
                                                  ),
                                                )}
                                              </ul>
                                            ) : (
                                              <p>
                                                No outdated sections reported.
                                              </p>
                                            )}
                                          </div>
                                        </div>
                                      </div>

                                      {/* DATA FRESHNESS */}
                                      <div className="data-quality-section">
                                        <div className="data-quality-section-heading">
                                          <h6>Data Freshness Monitoring</h6>
                                        </div>

                                        <div className="data-quality-freshness">
                                          <div className="freshness-item">
                                            <span>
                                              Financial Data Maximum Age
                                            </span>

                                            <strong>
                                              {freshnessThresholds.financial_data_max_age_days !=
                                              null
                                                ? `${freshnessThresholds.financial_data_max_age_days} days`
                                                : "Not specified"}
                                            </strong>
                                          </div>

                                          <div className="freshness-item">
                                            <span>News Data Maximum Age</span>

                                            <strong>
                                              {freshnessThresholds.news_data_max_age_days !=
                                              null
                                                ? `${freshnessThresholds.news_data_max_age_days} days`
                                                : "Not specified"}
                                            </strong>
                                          </div>
                                        </div>

                                        <p className="data-quality-freshness-note">
                                          These values are configured freshness
                                          thresholds, not measured data ages.
                                        </p>
                                      </div>

                                      {/* OBSERVATIONS */}
                                      <div className="data-quality-section">
                                        <div className="data-quality-section-heading">
                                          <h6>Quality Observations</h6>
                                        </div>

                                        {dataQualityObservations.length > 0 ? (
                                          <div className="data-quality-observations">
                                            {dataQualityObservations.map(
                                              (observation, index) => (
                                                <div
                                                  className="data-quality-observation"
                                                  key={index}
                                                >
                                                  <span className="observation-indicator">
                                                    !
                                                  </span>

                                                  <p>{observation}</p>
                                                </div>
                                              ),
                                            )}
                                          </div>
                                        ) : (
                                          <p className="data-quality-empty">
                                            No additional observations reported.
                                          </p>
                                        )}
                                      </div>

                                      {/* FOOTER */}
                                      <div className="data-quality-footer">
                                        <span>Analysis Status</span>

                                        <strong>
                                          {String(
                                            dataQualityData.analysis_status ||
                                              component?.service_status ||
                                              "Unavailable",
                                          ).replace(/_/g, " ")}
                                        </strong>
                                      </div>
                                    </div>
                                  )}

                                  {/* =========================================
              ML RISK SCORE VISUALIZATION
          ========================================= */}

                                  {isMLComponent && (
                                    <RiskScoreVisualization
                                      component={componentData}
                                    />
                                  )}

                                  {/* =========================================
              GENERIC STRUCTURED DATA
              Only for components without custom visuals.
          ========================================= */}

                                  {!isHistoricalVolatility &&
                                    !isMaximumDrawdown &&
                                    !isFinancialRisks &&
                                    !isSectorRisks &&
                                    !isDataQuality &&
                                    !isAgentConflicts &&
                                    !isMLComponent && (
                                      <RiskStructuredData
                                        data={componentData}
                                      />
                                    )}
                                </div>
                              ) : (
                                <div className="risk-component-unavailable">
                                  <p>
                                    {component?.message ||
                                      component?.error ||
                                      `The ${componentTitle} component is currently unavailable.`}
                                  </p>
                                </div>
                              )}
                            </div>
                          );
                        })
                    ) : (
                      <p className="risk-empty-message">
                        No individual risk components were returned by the
                        backend.
                      </p>
                    )}
                  </div>
{drawdownProfitLossAnalysis?.status ===
                                    "success" && (
                                    <div className="one-year-drawdown-section">
                                      <div className="risk-visual-header">
                                        <div>
                                          <span className="risk-visual-eyebrow">
                                            ONE-YEAR PERFORMANCE AND RISK
                                          </span>
                                          <h5>
                                            Cumulative Profit vs Maximum
                                            Drawdown
                                          </h5>
                                        </div>

                                        <span className="risk-visual-unit">
                                          {
                                            drawdownMetrics.number_of_observations
                                          }{" "}
                                          Observations
                                        </span>
                                      </div>

                                      <div className="one-year-drawdown-metrics">
                                        <div className="one-year-metric-card">
                                          <span>Maximum Drawdown</span>
                                          <strong className="dd-negative">
                                            {Number(
                                              drawdownMetrics.maximum_drawdown,
                                            ).toFixed(2)}
                                            %
                                          </strong>
                                        </div>

                                        <div className="one-year-metric-card">
                                          <span>Maximum Profit Run-Up</span>
                                          <strong className="dd-positive">
                                            +
                                            {Number(
                                              drawdownMetrics.maximum_profit_runup,
                                            ).toFixed(2)}
                                            %
                                          </strong>
                                        </div>

                                        <div className="one-year-metric-card">
                                          <span>Maximum Single-Day Gain</span>
                                          <strong className="dd-positive">
                                            +
                                            {Number(
                                              drawdownMetrics.maximum_single_day_gain,
                                            ).toFixed(2)}
                                            %
                                          </strong>
                                        </div>

                                        <div className="one-year-metric-card">
                                          <span>Maximum Single-Day Loss</span>
                                          <strong className="dd-negative">
                                            {Number(
                                              drawdownMetrics.maximum_single_day_loss,
                                            ).toFixed(2)}
                                            %
                                          </strong>
                                        </div>
                                      </div>

                                      <div className="one-year-drawdown-chart">
                                        <DrawdownProfitLossChart
                                          data={drawdownChartData}
                                        />
                                      </div>

                                      <p className="one-year-drawdown-note">
                                        Cumulative profit is measured relative
                                        to the first closing price in the
                                        selected period. Drawdown is measured
                                        from the running historical peak.
                                        Dividends, fees and taxes are excluded.
                                      </p>
                                    </div>
                                  )}
                  {/* =========================================================
    ALTERNATIVE SCENARIOS — STANDALONE REPORT SECTION
========================================================= */}

                  {alternativeScenarios && (
                    <section className="alternative-scenarios-visual">
                      <div className="alternative-scenarios-header">
                        <div>
                          <span className="alternative-scenarios-eyebrow">
                            MARKET SCENARIO ANALYSIS
                          </span>

                          <h3>Alternative Scenarios</h3>

                          <p>
                            Rule-based analysis of possible bullish, bearish,
                            and neutral market environments.
                          </p>
                        </div>

                        <span
                          className={`alternative-status ${
                            String(
                              alternativeScenarios.service_status || "",
                            ).toLowerCase() === "completed"
                              ? "status-completed"
                              : "status-warning"
                          }`}
                        >
                          {alternativeScenarios.service_status || "Unavailable"}
                        </span>
                      </div>

                      {/* Overall Direction */}

                      <div className="alternative-direction-card">
                        <div>
                          <span className="alternative-label">
                            Overall Direction
                          </span>

                          <h2>
                            {String(
                              alternativeScenarios.overall_direction ||
                                "Unknown",
                            ).replaceAll("_", " ")}
                          </h2>
                        </div>

                        <div className="alternative-direction-icon">
                          <span>
                            {String(
                              alternativeScenarios.overall_direction || "",
                            ).toLowerCase() === "bullish"
                              ? "↗"
                              : String(
                                    alternativeScenarios.overall_direction ||
                                      "",
                                  ).toLowerCase() === "bearish"
                                ? "↘"
                                : "↔"}
                          </span>
                        </div>
                      </div>

                      {/* Scenario Support */}

                      <div className="scenario-support-section">
                        <h4>Scenario Support</h4>

                        <p className="scenario-support-description">
                          Number of supporting evidence points identified for
                          each scenario. These counts are not probabilities.
                        </p>

                        <div className="scenario-support-grid">
                          {["bullish", "bearish", "neutral"].map((scenario) => {
                            const count = Number(
                              alternativeScenarios.scenario_support?.[
                                scenario
                              ] || 0,
                            );

                            return (
                              <div
                                key={scenario}
                                className={`scenario-support-card scenario-${scenario}`}
                              >
                                <span className="scenario-name">
                                  {scenario}
                                </span>

                                <strong>{count}</strong>

                                <span className="scenario-support-caption">
                                  Supporting evidence
                                </span>
                              </div>
                            );
                          })}
                        </div>
                        {/* Scenario Support Chart */}

                        <div className="scenario-chart-section">
                          <h4>Scenario Support Distribution</h4>

                          <p>
                            Comparison of supporting evidence across the three
                            possible market scenarios.
                          </p>

                          <div className="scenario-chart-container">
                            <ResponsiveContainer width="100%" height="100%">
                              <BarChart
                                data={[
                                  {
                                    scenario: "Bullish",
                                    count: Number(
                                      alternativeScenarios.scenario_support
                                        ?.bullish || 0,
                                    ),
                                  },
                                  {
                                    scenario: "Bearish",
                                    count: Number(
                                      alternativeScenarios.scenario_support
                                        ?.bearish || 0,
                                    ),
                                  },
                                  {
                                    scenario: "Neutral",
                                    count: Number(
                                      alternativeScenarios.scenario_support
                                        ?.neutral || 0,
                                    ),
                                  },
                                ]}
                                layout="vertical"
                                margin={{
                                  top: 10,
                                  right: 25,
                                  left: 15,
                                  bottom: 10,
                                }}
                              >
                                <CartesianGrid
                                  strokeDasharray="3 3"
                                  stroke="rgba(255,255,255,0.08)"
                                  horizontal={false}
                                />

                                <XAxis
                                  type="number"
                                  allowDecimals={false}
                                  tick={{ fill: "#999", fontSize: 11 }}
                                  axisLine={{ stroke: "#444" }}
                                  tickLine={false}
                                />

                                <YAxis
                                  type="category"
                                  dataKey="scenario"
                                  tick={{ fill: "#d8d8d8", fontSize: 12 }}
                                  axisLine={false}
                                  tickLine={false}
                                  width={75}
                                />

                                <Tooltip
                                  cursor={{ fill: "rgba(216,180,90,0.08)" }}
                                  contentStyle={{
                                    background: "#191919",
                                    border: "1px solid rgba(216,180,90,0.3)",
                                    borderRadius: "8px",
                                    color: "#fff",
                                  }}
                                  formatter={(value) => [
                                    `${value} evidence points`,
                                    "Supporting Evidence",
                                  ]}
                                />

                                <Bar
                                  dataKey="count"
                                  fill="#d8b45a"
                                  radius={[0, 5, 5, 0]}
                                  barSize={24}
                                  minPointSize={0}
                                />
                              </BarChart>
                            </ResponsiveContainer>
                          </div>

                          <div className="scenario-chart-note">
                            Evidence counts represent supporting findings, not
                            probabilities or predicted market returns.
                          </div>
                        </div>
                      </div>

                      {/* Individual Scenarios */}

                      <div className="scenario-details-section">
                        <h4>Scenario Analysis</h4>

                        <div className="scenario-details-grid">
                          {(Array.isArray(alternativeScenarios.scenarios)
                            ? alternativeScenarios.scenarios
                            : []
                          ).map((scenario, index) => {
                            const scenarioName = String(
                              scenario?.scenario || "unknown",
                            ).toLowerCase();

                            const supportingEvidence = Array.isArray(
                              scenario?.supporting_evidence,
                            )
                              ? scenario.supporting_evidence
                              : [];

                            const keyRisks = Array.isArray(scenario?.key_risks)
                              ? scenario.key_risks
                              : [];

                            return (
                              <article
                                key={`${scenarioName}-${index}`}
                                className={`scenario-detail-card scenario-card-${scenarioName}`}
                              >
                                <div className="scenario-card-header">
                                  <h5>{scenarioName.replaceAll("_", " ")}</h5>

                                  <span className="scenario-evidence-count">
                                    {supportingEvidence.length} evidence points
                                  </span>
                                </div>

                                <p className="scenario-description">
                                  {scenario?.description ||
                                    "No scenario description available."}
                                </p>

                                <div className="scenario-information-block">
                                  <h6>Supporting Evidence</h6>

                                  {supportingEvidence.length > 0 ? (
                                    <ul>
                                      {supportingEvidence.map(
                                        (item, itemIndex) => (
                                          <li key={itemIndex}>{item}</li>
                                        ),
                                      )}
                                    </ul>
                                  ) : (
                                    <p className="scenario-no-data">
                                      No supporting evidence available.
                                    </p>
                                  )}
                                </div>

                                <div className="scenario-outcome-block">
                                  <h6>Potential Outcome</h6>

                                  <p>
                                    {scenario?.potential_outcome ||
                                      "No potential outcome available."}
                                  </p>
                                </div>

                                <div className="scenario-risks-block">
                                  <h6>Key Risks</h6>

                                  {keyRisks.length > 0 ? (
                                    <ul>
                                      {keyRisks.map((risk, riskIndex) => (
                                        <li key={riskIndex}>{risk}</li>
                                      ))}
                                    </ul>
                                  ) : (
                                    <p className="scenario-no-data">
                                      No key risks reported.
                                    </p>
                                  )}
                                </div>
                              </article>
                            );
                          })}
                        </div>
                      </div>

                      {/* Evidence Summary */}

                      {/* Evidence Direction Visualization */}

                      <div className="evidence-direction-visual">
                        <div className="evidence-direction-header">
                          <h4>Evidence Direction Analysis</h4>
                          <p>
                            Directional comparison across MarketMind AI
                            analytical agents.
                          </p>
                        </div>

                        <div className="evidence-direction-grid">
                          {[
                            {
                              label: "Technical Analysis",
                              value:
                                alternativeScenarios.evidence_summary
                                  ?.technical_direction,
                            },
                            {
                              label: "Fundamental Analysis",
                              value:
                                alternativeScenarios.evidence_summary
                                  ?.fundamental_direction,
                            },
                            {
                              label: "Prediction Analysis",
                              value:
                                alternativeScenarios.evidence_summary
                                  ?.prediction_direction,
                            },
                            {
                              label: "News Sentiment",
                              value:
                                alternativeScenarios.evidence_summary
                                  ?.news_direction,
                            },
                          ].map((item, index) => {
                            const direction = String(
                              item.value || "unavailable",
                            ).toLowerCase();

                            const directionClass =
                              direction.includes("bullish") ||
                              direction.includes("positive")
                                ? "evidence-positive"
                                : direction.includes("bearish") ||
                                    direction.includes("negative")
                                  ? "evidence-negative"
                                  : direction.includes("neutral")
                                    ? "evidence-neutral"
                                    : "evidence-unavailable";

                            return (
                              <div
                                className={`evidence-direction-item ${directionClass}`}
                                key={index}
                              >
                                <div className="evidence-direction-indicator">
                                  <span />
                                </div>

                                <div className="evidence-direction-content">
                                  <span className="evidence-direction-label">
                                    {item.label}
                                  </span>

                                  <strong>
                                    {direction.replaceAll("_", " ")}
                                  </strong>
                                </div>
                              </div>
                            );
                          })}
                        </div>

                        <div className="evidence-direction-interpretation">
                          <span>Analytical Observation</span>
                          <p>
                            Different analytical agents may produce different
                            directional findings. These differences should be
                            evaluated alongside the underlying evidence and
                            model reliability.
                          </p>
                        </div>
                      </div>

                      <div className="scenario-evidence-summary">
                        <h4>Evidence Summary</h4>

                        <div className="scenario-evidence-grid">
                          {[
                            {
                              label: "Technical Direction",
                              value:
                                alternativeScenarios.evidence_summary
                                  ?.technical_direction,
                            },
                            {
                              label: "Fundamental Direction",
                              value:
                                alternativeScenarios.evidence_summary
                                  ?.fundamental_direction,
                            },
                            {
                              label: "Prediction Direction",
                              value:
                                alternativeScenarios.evidence_summary
                                  ?.prediction_direction,
                            },
                            {
                              label: "News Direction",
                              value:
                                alternativeScenarios.evidence_summary
                                  ?.news_direction,
                            },
                            {
                              label: "Prediction Beats Baseline",
                              value:
                                alternativeScenarios.evidence_summary
                                  ?.prediction_model_beats_baseline,
                              booleanValue: true,
                            },
                          ].map((item, index) => {
                            let displayValue = "Unavailable";

                            if (
                              item.value !== undefined &&
                              item.value !== null
                            ) {
                              displayValue = item.booleanValue
                                ? item.value
                                  ? "Yes"
                                  : "No"
                                : String(item.value).replaceAll("_", " ");
                            }

                            return (
                              <div
                                className="scenario-evidence-item"
                                key={index}
                              >
                                <span>{item.label}</span>
                                <strong>{displayValue}</strong>
                              </div>
                            );
                          })}
                        </div>
                      </div>

                      {/* Limitations */}

                      {Array.isArray(alternativeScenarios.limitations) &&
                        alternativeScenarios.limitations.length > 0 && (
                          <div className="scenario-limitations">
                            <h4>Analysis Limitations</h4>

                            <ul>
                              {alternativeScenarios.limitations.map(
                                (limitation, index) => (
                                  <li key={index}>{limitation}</li>
                                ),
                              )}
                            </ul>
                          </div>
                        )}

                      {/* Disclaimer */}

                      {alternativeScenarios.disclaimer && (
                        <div className="scenario-disclaimer">
                          <span>Important Disclaimer</span>
                          <p>{alternativeScenarios.disclaimer}</p>
                        </div>
                      )}
                    </section>
                  )}

                  {/* Risk Disclaimer */}

                  <div className="risk-report-disclaimer">
                    <strong>Important Risk Disclaimer</strong>

                    <p>
                      Risk classifications and model-estimated scores are
                      analytical estimates based on available historical and
                      financial data. They do not guarantee future market
                      performance. Sector risks represent potential exposures,
                      not necessarily confirmed events. Machine learning class
                      scores should not be interpreted as calibrated
                      probabilities. Alternative scenarios represent possible
                      outcomes, not guaranteed forecasts. This report is for
                      research and informational purposes only and is not
                      personalized investment advice.
                    </p>
                  </div>
                </>
              ) : (
                <p className="risk-empty-message">
                  {riskAnalysis?.message ||
                    "Risk analysis is unavailable for this research report."}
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
