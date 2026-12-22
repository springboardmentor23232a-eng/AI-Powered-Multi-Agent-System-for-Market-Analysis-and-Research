
import React from "react";
import "./SupervisorExecution.css";

const SPECIALIST_AGENTS = [
  {
    key: "technical",
    name: "Technical Agent",
    description: "Price trends, indicators and technical signals",
  },
  {
    key: "fundamental",
    name: "Fundamental Agent",
    description: "Financial performance and company fundamentals",
  },
  {
    key: "news",
    name: "News Agent",
    description: "Financial news collection and sentiment analysis",
  },
  {
    key: "risk",
    name: "Risk Agent",
    description: "Financial, market and portfolio risk assessment",
  },
];

const WORKFLOW_STAGE_NAMES = {
  prepare_research: "Research Preparation",
  technical: "Technical Analysis",
  fundamental: "Fundamental Analysis",
  news: "News Analysis",
  peer_comparison: "Peer Comparison",
  prediction: "Stock Prediction",
  prepare_risk: "Risk Preparation",
  risk: "Risk Analysis",
  finalize: "Final Report Generation",
};

function normalizeStatus(value) {
  const status = String(value || "Unavailable")
    .trim()
    .toLowerCase();

  if (status === "completed") return "Completed";
  if (status === "processing") return "Processing";
  if (status === "pending") return "Pending";
  if (status === "failed") return "Failed";
  if (status === "skipped") return "Skipped";

  return "Unavailable";
}

function getStatusClass(status) {
  return status.toLowerCase().replaceAll(" ", "-");
}

function formatText(value) {
  if (value === null || value === undefined) {
    return "Not available";
  }

  if (typeof value === "string") {
    return value;
  }

  if (typeof value === "number" || typeof value === "boolean") {
    return String(value);
  }

  if (typeof value === "object") {
    return (
      value.message ||
      value.description ||
      value.error ||
      JSON.stringify(value)
    );
  }

  return String(value);
}

function formatConflictType(value) {
  return String(value || "Unspecified conflict")
    .replaceAll("_", " ")
    .replace(/\b\w/g, (character) => character.toUpperCase());
}

function formatDuration(seconds) {
  const value = Number(seconds);

  if (!Number.isFinite(value) || value < 0) {
    return "Not available";
  }

  if (value < 1) {
    return `${(value * 1000).toFixed(0)} ms`;
  }

  if (value < 60) {
    return `${value.toFixed(2)} sec`;
  }

  const minutes = Math.floor(value / 60);
  const remainingSeconds = (value % 60).toFixed(1);

  return `${minutes}m ${remainingSeconds}s`;
}

function SupervisorExecution({ report }) {
  if (!report || typeof report !== "object") {
    return null;
  }

  const execution = report.agent_execution;
  const supporting = report.supporting_analysis_status || {};

  // Do not show a Supervisor panel for legacy reports.
  if (!execution || typeof execution !== "object") {
    return null;
  }

  const statuses = execution.statuses || {};
  const errors = execution.errors || {};
  const retryCounts = execution.retry_counts || {};

  const completedAgents = Array.isArray(execution.completed_agents)
    ? execution.completed_agents
    : [];

  const failedAgents = Array.isArray(execution.failed_agents)
    ? execution.failed_agents
    : [];

  const skippedAgents = Array.isArray(execution.skipped_agents)
    ? execution.skipped_agents
    : [];

  const pendingAgents = Array.isArray(execution.pending_agents)
    ? execution.pending_agents
    : [];

  const missingInformation = Array.isArray(report.missing_information)
    ? report.missing_information
    : [];

  const agentStatuses = SPECIALIST_AGENTS.map((agent) => ({
    ...agent,
    status: normalizeStatus(statuses[agent.key]),
  }));

  const completedCount = agentStatuses.filter(
    (agent) => agent.status === "Completed",
  ).length;

  const failedCount = agentStatuses.filter(
    (agent) => agent.status === "Failed",
  ).length;

  const skippedCount = agentStatuses.filter(
    (agent) => agent.status === "Skipped",
  ).length;

  const totalAgents =
    Number(execution.total_agents) > 0
      ? Number(execution.total_agents)
      : SPECIALIST_AGENTS.length;

  const processingCount = agentStatuses.filter(
    (agent) => agent.status === "Processing",
  ).length;

  const pendingCount = agentStatuses.filter(
    (agent) => agent.status === "Pending",
  ).length;

  const allStatusesReported = SPECIALIST_AGENTS.every(
    (agent) => agent.status !== "Unavailable",
  );

  const overallStatus = report.error_message
    ? "Failed"
    : failedCount > 0 ||
        skippedCount > 0 ||
        pendingCount > 0 ||
        processingCount > 0 ||
        supporting.peer_comparison_available === false ||
        supporting.prediction_available === false ||
        supporting.conflict_analysis_available === false
      ? "Completed with warnings"
      : allStatusesReported && completedCount === SPECIALIST_AGENTS.length
        ? "Completed"
        : "Completed with warnings";

  const progressPercentage =
    totalAgents > 0
      ? Math.min(100, Math.round((completedCount / totalAgents) * 100))
      : 0;

  const getRetryCount = (key) => {
    const count = Number(retryCounts[key]);
    return Number.isFinite(count) && count >= 0 ? count : 0;
  };

  const getAgentError = (key) => {
    return errors[key] ? formatText(errors[key]) : null;
  };

  const supportingAnalyses = [
    {
      key: "peer_comparison_available",
      title: "Peer Comparison",
      description: "Industry and competitor benchmarking",
    },
    {
      key: "prediction_available",
      title: "Stock Prediction",
      description: "Machine learning price forecast",
    },
    {
      key: "conflict_analysis_available",
      title: "Conflict Analysis",
      description: "Consistency between agent findings",
    },
  ];

  const getAvailability = (value) => {
    if (value === true) return "Available";
    if (value === false) return "Unavailable";
    return "Not reported";
  };

  // -------------------------------------------------
  // WORKFLOW TIMING
  // -------------------------------------------------

  const workflowTiming = report.workflow_timing || {};

  const totalElapsedSeconds = Number(
    workflowTiming.total_elapsed_sec,
  );

  const hasValidTotalTime =
    Number.isFinite(totalElapsedSeconds) &&
    totalElapsedSeconds >= 0;

  const rawStageDurations =
    workflowTiming.stage_durations_sec || {};

  const stageDurations = Object.entries(rawStageDurations)
    .map(([key, duration]) => ({
      key,
      name: WORKFLOW_STAGE_NAMES[key] || formatConflictType(key),
      duration: Number(duration),
    }))
    .filter(
      (stage) =>
        Number.isFinite(stage.duration) &&
        stage.duration >= 0,
    )
    .sort((a, b) => b.duration - a.duration);

  const longestStageDuration =
    stageDurations.length > 0
      ? Math.max(...stageDurations.map((stage) => stage.duration))
      : 0;

  const hasWorkflowTiming =
    hasValidTotalTime && stageDurations.length > 0;

  const timingNote =
    workflowTiming.timing_note ||
    "Parallel workflow stages can overlap. Their durations should not be added together.";

  const conflicts = Array.isArray(report.conflicts)
    ? report.conflicts
    : [];

  return (
    <section className="supervisor-execution">
      <div className="supervisor-heading">
        <div>
          <span className="supervisor-eyebrow">
            LANGGRAPH ORCHESTRATION
          </span>

          <h3>Supervisor Execution</h3>

          <p>
            Overview of research orchestration, specialist agent
            execution and supporting analysis.
          </p>
        </div>

        <span
          className={`supervisor-overall-status ${getStatusClass(
            overallStatus,
          )}`}
        >
          {overallStatus}
        </span>
      </div>

      {/* Execution Summary */}

      <div className="supervisor-summary-grid">
        <div className="supervisor-summary-card">
          <span>Total Agents</span>
          <strong>{totalAgents}</strong>
        </div>

        <div className="supervisor-summary-card completed">
          <span>Completed</span>
          <strong>{completedCount}</strong>
        </div>

        <div className="supervisor-summary-card failed">
          <span>Failed</span>
          <strong>{failedCount}</strong>
        </div>

        <div className="supervisor-summary-card skipped">
          <span>Skipped</span>
          <strong>{skippedCount}</strong>
        </div>
      </div>

      {/* Workflow Timing Breakdown */}

      {hasWorkflowTiming && (
        <div className="supervisor-section supervisor-timing-section">
          <div className="supervisor-section-heading">
            <h4>Workflow Timing Breakdown</h4>
            <span>Execution Metrics</span>
          </div>

          <div className="supervisor-timing-total">
            <div>
              <span>Total Workflow Elapsed Time</span>
              <strong>
                {formatDuration(totalElapsedSeconds)}
              </strong>
            </div>

            <div className="supervisor-timing-total-label">
              <span>Measured by Supervisor</span>
            </div>
          </div>

          <div className="supervisor-timing-heading">
            <div>
              <h5>Stage Execution Duration</h5>
              <p>
                Stages are ranked by their measured execution
                duration.
              </p>
            </div>
          </div>

          <div className="supervisor-timing-list">
            {stageDurations.map((stage, index) => {
              const percentage =
                longestStageDuration > 0
                  ? (stage.duration / longestStageDuration) * 100
                  : 0;

              return (
                <div
                  className="supervisor-timing-item"
                  key={stage.key}
                >
                  <div className="supervisor-timing-item-heading">
                    <div className="supervisor-timing-stage-name">
                      <span className="supervisor-timing-rank">
                        {index + 1}
                      </span>

                      <span>{stage.name}</span>
                    </div>

                    <strong>
                      {formatDuration(stage.duration)}
                    </strong>
                  </div>

                  <div className="supervisor-timing-track">
                    <div
                      className="supervisor-timing-fill"
                      style={{
                        width: `${percentage}%`,
                      }}
                    />
                  </div>
                </div>
              );
            })}
          </div>

          <div className="supervisor-timing-note">
            <strong>How to interpret these measurements</strong>
            <p>{formatText(timingNote)}</p>
            <p>
              The bars compare individual stage durations
              against the longest stage. They do not represent
              percentages of total workflow elapsed time.
            </p>
          </div>
        </div>
      )}

      {/* Execution Progress */}

      <div className="supervisor-progress-section">
        <div className="supervisor-progress-heading">
          <span>Agent Completion</span>
          <strong>{progressPercentage}%</strong>
        </div>

        <div
          className="supervisor-progress-track"
          role="progressbar"
          aria-valuenow={progressPercentage}
          aria-valuemin="0"
          aria-valuemax="100"
        >
          <div
            className="supervisor-progress-fill"
            style={{ width: `${progressPercentage}%` }}
          />
        </div>

        <div className="supervisor-progress-caption">
          {completedCount} of {totalAgents} specialist agents completed
        </div>
      </div>

      {/* Specialist Agents */}

      <div className="supervisor-section">
        <div className="supervisor-section-heading">
          <h4>Specialist Agent Execution</h4>
          <span>{SPECIALIST_AGENTS.length} Agents</span>
        </div>

        <div className="supervisor-agent-list">
          {agentStatuses.map((agent) => {
            const retryCount = getRetryCount(agent.key);
            const errorMessage = getAgentError(agent.key);

            return (
              <div className="supervisor-agent-card" key={agent.key}>
                <div className="supervisor-agent-main">
                  <div className="supervisor-agent-information">
                    <h5>{agent.name}</h5>
                    <p>{agent.description}</p>
                  </div>

                  <span
                    className={`supervisor-agent-status ${getStatusClass(
                      agent.status,
                    )}`}
                  >
                    {agent.status}
                  </span>
                </div>

                <div className="supervisor-agent-meta">
                  <span>
                    <strong>Retries:</strong> {retryCount}
                  </span>

                  {agent.status === "Failed" && (
                    <span className="supervisor-agent-error">
                      {errorMessage || "No error details provided."}
                    </span>
                  )}

                  {agent.status === "Skipped" && (
                    <span className="supervisor-agent-error">
                      Agent execution was skipped.
                    </span>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Supporting Analyses */}

      <div className="supervisor-section">
        <div className="supervisor-section-heading">
          <h4>Supporting Analyses</h4>
        </div>

        <div className="supervisor-supporting-grid">
          {supportingAnalyses.map((item) => {
            const availability = getAvailability(supporting[item.key]);

            return (
              <div className="supervisor-supporting-card" key={item.key}>
                <div>
                  <h5>{item.title}</h5>
                  <p>{item.description}</p>
                </div>

                <span
                  className={`supervisor-availability ${getStatusClass(
                    availability,
                  )}`}
                >
                  {availability}
                </span>
              </div>
            );
          })}
        </div>

        {supporting.conflict_analysis_status && (
          <div className="supervisor-conflict-count">
            Conflict analysis status:{" "}
            <strong>{formatText(supporting.conflict_analysis_status)}</strong>
          </div>
        )}

        {Number.isFinite(Number(supporting.detected_conflict_count)) &&
          supporting.detected_conflict_count !== null &&
          supporting.detected_conflict_count !== undefined && (
            <div className="supervisor-conflict-count">
              Detected conflicts:{" "}
              <strong>{Number(supporting.detected_conflict_count)}</strong>
            </div>
          )}
      </div>

      {/* Conflict Details */}

      {conflicts.length > 0 && (
        <div className="supervisor-section">
          <div className="supervisor-section-heading">
            <h4>Detected Conflicts</h4>
            <span>{conflicts.length} Conflicts</span>
          </div>

          <div className="supervisor-conflict-list">
            {conflicts.map((conflict, index) => (
              <div className="supervisor-conflict-card" key={index}>
                <div className="supervisor-conflict-header">
                  <h5>{formatConflictType(conflict.conflict_type)}</h5>

                  <span
                    className={`supervisor-conflict-severity ${getStatusClass(
                      conflict.severity || "unknown",
                    )}`}
                  >
                    {formatText(conflict.severity || "Unspecified severity")}
                  </span>
                </div>

                {conflict.technical_finding && (
                  <div className="supervisor-conflict-finding">
                    <strong>Technical Finding</strong>
                    <p>{formatText(conflict.technical_finding)}</p>
                  </div>
                )}

                {conflict.prediction_finding && (
                  <div className="supervisor-conflict-finding">
                    <strong>Prediction Finding</strong>
                    <p>{formatText(conflict.prediction_finding)}</p>
                  </div>
                )}

                {conflict.explanation && (
                  <div className="supervisor-conflict-explanation">
                    <strong>Explanation</strong>
                    <p>{formatText(conflict.explanation)}</p>
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Warnings and Missing Information */}

      {(missingInformation.length > 0 || report.error_message) && (
        <div className="supervisor-warnings">
          <div className="supervisor-section-heading">
            <h4>Warnings and Missing Information</h4>
          </div>

          {report.error_message && (
            <div className="supervisor-warning-item">
              {formatText(report.error_message)}
            </div>
          )}

          {missingInformation.map((item, index) => (
            <div className="supervisor-warning-item" key={index}>
              {formatText(item)}
            </div>
          ))}
        </div>
      )}

      <div className="supervisor-footer">
        <span>Execution report generated by MarketMind AI Supervisor</span>
      </div>
    </section>
  );
}

export default SupervisorExecution;
