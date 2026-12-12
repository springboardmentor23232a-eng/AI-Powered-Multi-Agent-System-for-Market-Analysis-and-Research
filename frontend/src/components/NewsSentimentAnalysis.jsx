
import {
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
  Tooltip,
  Legend,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
} from "recharts";

import "./NewsSentimentAnalysis.css";

const SENTIMENT_COLORS = {
  positive: "#16a34a",
  negative: "#dc2626",
  neutral: "#64748b",
  unavailable: "#94a3b8",
};

function formatDate(value) {
  if (!value) return "Date unavailable";

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) return "Date unavailable";

  return date.toLocaleString("en-IN", {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

function formatLabel(value) {
  if (!value) return "N/A";

  return String(value)
    .replaceAll("_", " ")
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function formatConfidence(value) {
  if (value === null || value === undefined || value === "") {
    return "N/A";
  }

  const number = Number(value);

  if (!Number.isFinite(number)) return "N/A";

  return `${(number <= 1 ? number * 100 : number).toFixed(1)}%`;
}

function safeSourceUrl(value) {
  if (!value) return null;

  try {
    const url = new URL(value);

    if (url.protocol === "https:" || url.protocol === "http:") {
      return url.href;
    }

    return null;
  } catch {
    return null;
  }
}

function createChartData(distribution) {
  if (!distribution || typeof distribution !== "object") return [];

  return Object.entries(distribution)
    .filter(([, value]) => Number.isFinite(Number(value)))
    .map(([name, value]) => ({
      name: formatLabel(name),
      key: name,
      value: Number(value),
    }))
    .filter((item) => item.value > 0);
}

function MetricCard({ label, value, description }) {
  return (
    <div className="news-metric-card">
      <span>{label}</span>
      <strong>{value ?? 0}</strong>
      {description && <small>{description}</small>}
    </div>
  );
}

function SentimentBadge({ sentiment }) {
  const normalized = String(sentiment || "unavailable").toLowerCase();

  return (
    <span className={`news-sentiment-badge sentiment-${normalized}`}>
      {formatLabel(normalized)}
    </span>
  );
}

function RelevanceBadge({ relevance }) {
  const normalized = String(relevance || "uncertain").toLowerCase();

  return (
    <span
      className={`news-relevance-badge relevance-${normalized.replaceAll("_", "-")}`}
    >
      {formatLabel(normalized)}
    </span>
  );
}

// NEW: Official announcement assessment component
function OfficialAnnouncementAssessment({ announcement }) {
  if (!announcement || typeof announcement !== "object") {
    return (
      <div className="news-official-announcement">
        <strong>Official Announcement Assessment</strong>
        <p>Official announcement information is unavailable.</p>
      </div>
    );
  }

  const isOfficial =
    announcement.is_official_announcement_source === true;

  const sourceClassification =
    announcement.source_classification ||
    announcement.announcement_type ||
    "unknown";

  const sourceDomain = announcement.source_domain || "Unavailable";

  const matchedDomain = announcement.matched_domain || "No domain matched";

  const reason =
    announcement.reason || "No classification explanation available.";

  return (
    <div className="news-official-announcement">
      <div className="news-official-announcement-heading">
        <strong>Official Announcement Assessment</strong>

        <span
          className={`news-official-badge ${
            isOfficial ? "official-source" : "non-official-source"
          }`}
        >
          {isOfficial ? "Official Source Match" : "Not Confirmed Official"}
        </span>
      </div>

      <div className="news-official-details">
        <div>
          <span>Source Classification</span>
          <strong>{formatLabel(sourceClassification)}</strong>
        </div>

        <div>
          <span>Source Domain</span>
          <strong>{sourceDomain}</strong>
        </div>

        <div>
          <span>Matched Official Domain</span>
          <strong>{matchedDomain}</strong>
        </div>

        <div>
          <span>Announcement Status</span>
          <strong>
            {formatLabel(announcement.announcement_status || "unverified")}
          </strong>
        </div>

        <div>
          <span>Content Independently Verified</span>
          <strong>
            {announcement.content_independently_verified === true
              ? "Yes"
              : "No"}
          </strong>
        </div>
      </div>

      <div className="news-official-reason">
        <strong>Source Assessment</strong>
        <p>{reason}</p>
      </div>

      <p className="news-official-disclaimer">
        An official domain match identifies the source as belonging to a
        configured company, exchange, or regulatory domain. It does not
        independently verify the announcement's content or claims.
      </p>
    </div>
  );
}

function NewsArticleCard({ article, index }) {
  const relevance = article.company_relevance || {};
  const sentiment = article.sentiment_analysis || {};
  const events = article.corporate_events || {};
  const summary = article.news_summary || {};
  const validation = article.source_validation || {};

  // NEW: Read official announcement analysis from backend
  const announcement = article.official_announcement_analysis || {};

  const headline = article.headline || "Headline unavailable";

  const sourceUrl = safeSourceUrl(
    article.source_url || validation.source_url
  );

  const sentimentName = sentiment.sentiment || "unavailable";
  const relevanceName = relevance.relevance || "uncertain";

  const eventCategories = Array.isArray(events.event_categories)
    ? events.event_categories
    : [];

  const matchedTerms = Array.isArray(relevance.matched_terms)
    ? relevance.matched_terms
    : [];

  const articleSummary =
    summary.summary || article.summary || "No article summary available.";

  return (
    <article className="news-article-card">
      <div className="news-article-topline">
        <span className="news-article-number">ARTICLE {index + 1}</span>

        <span className="news-article-publisher">
          {article.publisher ||
            validation.original_publisher ||
            "Unknown publisher"}
        </span>
      </div>

      <h4>{headline}</h4>

      <div className="news-article-meta">
        <span>{formatDate(article.published_datetime_utc)}</span>
        <span>{formatLabel(article.news_type || "Financial News")}</span>
      </div>

      <div className="news-article-badges">
        <RelevanceBadge relevance={relevanceName} />
        <SentimentBadge sentiment={sentimentName} />

        {events.event_detected && (
          <span className="news-event-badge">Corporate Event</span>
        )}

        {announcement.is_official_announcement_source === true && (
          <span className="news-official-badge official-source">
            Official Source
          </span>
        )}
      </div>

      <div className="news-article-summary">
        <strong>Article Summary</strong>
        <p>{articleSummary}</p>
      </div>

      <div className="news-article-details">
        <div>
          <span>Sentiment Confidence</span>
          <strong>{formatConfidence(sentiment.confidence)}</strong>
        </div>

        <div>
          <span>Company Mentioned</span>
          <strong>
            {relevance.company_mentioned === true
              ? "Yes"
              : relevance.company_mentioned === false
                ? "No"
                : "Unknown"}
          </strong>
        </div>

        <div>
          <span>Company Specific</span>
          <strong>
            {relevance.company_specific === true
              ? "Yes"
              : relevance.company_specific === false
                ? "No"
                : "Unknown"}
          </strong>
        </div>

        <div>
          <span>Source Verification</span>
          <strong>
            {validation.independently_verified === true
              ? "Independently verified"
              : "Not independently verified"}
          </strong>
        </div>
      </div>

      {eventCategories.length > 0 && (
        <div className="news-article-events">
          <strong>Detected Corporate Events</strong>

          <div className="news-tag-list">
            {eventCategories.map((event) => (
              <span key={event}>{formatLabel(event)}</span>
            ))}
          </div>
        </div>
      )}

      {matchedTerms.length > 0 && (
        <div className="news-article-events">
          <strong>Matched Company Terms</strong>

          <div className="news-tag-list">
            {matchedTerms.map((term, termIndex) => (
              <span key={`${term}-${termIndex}`}>{term}</span>
            ))}
          </div>
        </div>
      )}

      {relevance.reason && (
        <div className="news-relevance-reason">
          <strong>Relevance Assessment</strong>
          <p>{relevance.reason}</p>
        </div>
      )}

      {/* NEW: Official announcement assessment */}
      <OfficialAnnouncementAssessment announcement={announcement} />

      <div className="news-source-information">
        <div>
          <strong>Source Information</strong>
          <span>
            {validation.source_classification
              ? formatLabel(validation.source_classification)
              : "Classification unavailable"}
          </span>
        </div>

        <div>
          <strong>Metadata Status</strong>
          <span>
            {validation.metadata_status
              ? formatLabel(validation.metadata_status)
              : "Unavailable"}
          </span>
        </div>

        <div>
          <strong>URL Status</strong>
          <span>
            {validation.url_valid === true
              ? "Valid URL format"
              : validation.url_valid === false
                ? "Invalid URL"
                : "Not assessed"}
          </span>
        </div>

        {validation.verification_note && <p>{validation.verification_note}</p>}
      </div>

      <div className="news-article-footer">
        {sourceUrl ? (
          <a href={sourceUrl} target="_blank" rel="noopener noreferrer">
            Read Original Source ↗
          </a>
        ) : (
          <span>Source link unavailable</span>
        )}

        <span>
          Analysis: {formatLabel(article.analysis_status || "Completed")}
        </span>
      </div>
    </article>
  );
}

function NewsSentimentAnalysis({ data }) {
  if (!data || typeof data !== "object") {
    return (
      <section className="news-analysis-section">
        <h3>News and Sentiment Analysis</h3>
        <p className="news-empty-message">
          News and sentiment analysis data is not available in this report.
        </p>
      </section>
    );
  }

  const sentimentDistribution = data.sentiment_distribution || {};

  const allArticlesSentiment =
    data.all_articles_sentiment_distribution || {};

  const relevanceDistribution = data.company_relevance_distribution || {};

  const eventDistribution = data.corporate_event_distribution || {};

  const articles = Array.isArray(data.articles) ? data.articles : [];

  const sentimentChartData = createChartData(sentimentDistribution);
  const allSentimentChartData = createChartData(allArticlesSentiment);
  const relevanceChartData = createChartData(relevanceDistribution);
  const eventChartData = createChartData(eventDistribution);

  const totalReceived = data.total_articles_received ?? articles.length;
  const totalAnalyzed = data.total_articles_analyzed ?? 0;
  const failedArticles = data.failed_articles ?? 0;

  const relevantCount = relevanceDistribution.relevant ?? 0;
  const uncertainCount = relevanceDistribution.uncertain ?? 0;
  const notRelevantCount = relevanceDistribution.not_relevant ?? 0;

  const confirmedSentimentScope =
    data.sentiment_distribution_scope ===
    "confirmed_relevant_articles_only";

  const confirmedEventScope =
    data.corporate_event_distribution_scope ===
    "confirmed_relevant_articles_only";

  return (
    <section className="news-analysis-section">
      {/* Header */}
      <div className="news-analysis-header">
        <div>
          <span className="news-section-eyebrow">
            MARKETMIND AI · NEWS INTELLIGENCE
          </span>

          <h3>News and Sentiment Analysis</h3>

          <p>
            Financial news, company relevance, sentiment classification,
            corporate events and source information.
          </p>
        </div>

        <span className="news-agent-status">
          {failedArticles === 0
            ? "Analysis Completed"
            : "Completed with Issues"}
        </span>
      </div>

      {/* Collection Summary */}
      <div className="news-metrics-grid">
        <MetricCard
          label="Articles Received"
          value={totalReceived}
          description="Collected from news sources"
        />

        <MetricCard
          label="Articles Analyzed"
          value={totalAnalyzed}
          description="Processed by the analysis pipeline"
        />

        <MetricCard
          label="Relevant Articles"
          value={relevantCount}
          description="Confirmed company-related news"
        />

        <MetricCard
          label="Uncertain Articles"
          value={uncertainCount}
          description="Company relevance requires caution"
        />

        <MetricCard
          label="Failed Articles"
          value={failedArticles}
          description="Could not be fully analyzed"
        />
      </div>

      {/* Company Relevance */}
      <div className="news-report-panel">
        <div className="news-panel-heading">
          <div>
            <h4>Company Relevance Assessment</h4>
            <p>
              Articles are classified according to their connection with the
              selected company.
            </p>
          </div>
        </div>

        <div className="news-relevance-summary">
          <div className="relevance-summary-item">
            <span className="relevance-dot dot-relevant" />
            <div>
              <strong>{relevantCount}</strong>
              <span>Relevant</span>
            </div>
          </div>

          <div className="relevance-summary-item">
            <span className="relevance-dot dot-uncertain" />
            <div>
              <strong>{uncertainCount}</strong>
              <span>Uncertain</span>
            </div>
          </div>

          <div className="relevance-summary-item">
            <span className="relevance-dot dot-not-relevant" />
            <div>
              <strong>{notRelevantCount}</strong>
              <span>Not Relevant</span>
            </div>
          </div>
        </div>

        {relevanceChartData.length > 0 && (
          <div className="news-chart-container">
            <ResponsiveContainer width="100%" height={280}>
              <PieChart>
                <Pie
                  data={relevanceChartData}
                  dataKey="value"
                  nameKey="name"
                  cx="50%"
                  cy="50%"
                  outerRadius={90}
                  label
                >
                  {relevanceChartData.map((entry) => (
                    <Cell
                      key={entry.key}
                      fill={
                        entry.key === "relevant"
                          ? "#16a34a"
                          : entry.key === "uncertain"
                            ? "#d97706"
                            : "#64748b"
                      }
                    />
                  ))}
                </Pie>

                <Tooltip />
                <Legend />
              </PieChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>

      {/* Sentiment Analysis */}
      <div className="news-report-panel">
        <div className="news-panel-heading">
          <div>
            <h4>Sentiment Distribution</h4>
            <p>
              {confirmedSentimentScope
                ? "This distribution includes confirmed relevant articles only."
                : "Sentiment distribution for the analyzed articles."}
            </p>
          </div>
        </div>

        {sentimentChartData.length > 0 ? (
          <>
            <div className="news-chart-container">
              <ResponsiveContainer width="100%" height={280}>
                <PieChart>
                  <Pie
                    data={sentimentChartData}
                    dataKey="value"
                    nameKey="name"
                    cx="50%"
                    cy="50%"
                    outerRadius={90}
                    label
                  >
                    {sentimentChartData.map((entry) => (
                      <Cell
                        key={entry.key}
                        fill={SENTIMENT_COLORS[entry.key] || "#94a3b8"}
                      />
                    ))}
                  </Pie>

                  <Tooltip />
                  <Legend />
                </PieChart>
              </ResponsiveContainer>
            </div>

            <div className="news-sentiment-counts">
              {sentimentChartData.map((item) => (
                <div className="news-sentiment-count" key={item.key}>
                  <span
                    className="sentiment-dot"
                    style={{
                      backgroundColor:
                        SENTIMENT_COLORS[item.key] || "#94a3b8",
                    }}
                  />

                  <span>{item.name}</span>
                  <strong>{item.value}</strong>
                </div>
              ))}
            </div>
          </>
        ) : (
          <p className="news-empty-message">
            No sentiment distribution is available.
          </p>
        )}

        {allSentimentChartData.length > 0 && (
          <div className="news-secondary-sentiment">
            <h5>Sentiment Across All Analyzed Articles</h5>

            <p>
              This includes relevant, uncertain and unrelated articles. It
              should not be interpreted as company-specific sentiment.
            </p>

            <div className="news-sentiment-counts">
              {allSentimentChartData.map((item) => (
                <div className="news-sentiment-count" key={item.key}>
                  <span
                    className="sentiment-dot"
                    style={{
                      backgroundColor:
                        SENTIMENT_COLORS[item.key] || "#94a3b8",
                    }}
                  />

                  <span>{item.name}</span>
                  <strong>{item.value}</strong>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Corporate Events */}
      <div className="news-report-panel">
        <div className="news-panel-heading">
          <div>
            <h4>Corporate Event Detection</h4>
            <p>
              {confirmedEventScope
                ? "Event counts below include confirmed relevant articles only."
                : "Detected event categories in the news analysis."}
            </p>
          </div>
        </div>

        {eventChartData.length > 0 ? (
          <div className="news-chart-container">
            <ResponsiveContainer width="100%" height={280}>
              <BarChart data={eventChartData}>
                <CartesianGrid strokeDasharray="3 3" />

                <XAxis
                  dataKey="name"
                  tick={{ fontSize: 11 }}
                  interval={0}
                  angle={-15}
                  textAnchor="end"
                  height={65}
                />

                <YAxis allowDecimals={false} />

                <Tooltip />

                <Bar
                  dataKey="value"
                  name="Detected Events"
                  fill="#6366f1"
                  radius={[6, 6, 0, 0]}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        ) : (
          <p className="news-empty-message">
            No corporate events were detected in confirmed relevant articles.
          </p>
        )}
      </div>

      {/* Article List */}
      <div className="news-articles-section">
        <div className="news-panel-heading">
          <div>
            <h4>Analyzed News Articles</h4>
            <p>
              Review article relevance, sentiment, detected events, official
              announcement assessment and source information.
            </p>
          </div>

          <span className="news-article-total">
            {articles.length} Articles
          </span>
        </div>

        {articles.length > 0 ? (
          <div className="news-articles-list">
            {articles.map((article, index) => (
              <NewsArticleCard
                key={article.news_id || `${article.headline}-${index}`}
                article={article}
                index={index}
              />
            ))}
          </div>
        ) : (
          <p className="news-empty-message">
            No individual news articles are available in this report.
          </p>
        )}
      </div>

      {/* Important Interpretation Note */}
      <div className="news-analysis-disclaimer">
        <strong>Important Information</strong>

        <p>
          Sentiment classification describes the language and tone of an
          article. It does not establish the truth of its claims or guarantee
          stock-price movement. Articles classified as uncertain should not
          be treated as confirmed company-related news. Source metadata and
          URL checks do not necessarily mean that an article or its claims
          have been independently verified. An official source classification
          indicates a configured domain match, not independent verification
          of the announcement content.
        </p>
      </div>
    </section>
  );
}

export default NewsSentimentAnalysis;
