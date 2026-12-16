# EquityLens – AI-Powered Multi-Agent Stock Research Analyst

An intelligent, web-based stock research platform that combines financial data retrieval, machine learning, technical indicators, news sentiment analysis, and multi-agent orchestration to generate comprehensive equity research reports.

## Overview

**EquityLens** is an AI-assisted stock research platform designed to simplify and organize the stock analysis process.

Users can search for companies across supported stock exchanges, monitor market performance, manage personalized watchlists, and initiate individual or multi-agent research tasks.

The platform uses specialized research agents to analyze different aspects of a stock, including financial fundamentals, technical trends, financial news, and investment risks. A LangGraph-based supervisor coordinates these agents and combines their findings into a consolidated research report.

The system is designed to provide evidence-based insights and structured analysis rather than guarantee future stock market performance.

## Key Features

### Module 1 – User Management & Research Workspace

- User registration and authentication.
- Email/password login and Google Sign-In.
- JWT-based authentication with secure cookie handling.
- User-specific data isolation.
- Personalized dashboard.
- Stock search and company selection.
- Multiple personalized watchlists.
- Persistent research preferences.
- Market and analysis-period configuration.
- Research task creation and history tracking.

### Module 2 – Market Data Retrieval & Stock Management

- Stock search by company name or ticker symbol.
- Support for NSE, BSE, NYSE, and NASDAQ.
- Historical stock price and market data retrieval using Yahoo Finance.
- Live market quote information where available.
- OHLCV historical price charts.
- Company profiles and financial statements.
- Multiple watchlists with stock management.
- Stock performance comparison.
- Exchange-specific ticker validation and handling.

### Module 3 – Fundamental Analysis Agent

Analyzes a company's financial health using historical financial statements and machine learning.

Features:
- Revenue and earnings trend analysis.
- Profitability analysis.
- Return on Equity (ROE) and Return on Assets (ROA).
- Liquidity and current ratio analysis.
- Debt-to-equity analysis.
- Operating cash flow evaluation.
- Financial statement data validation.
- Healthy, Moderate Risk, and High Risk classifications.
- Strengths and weaknesses identification.
- Machine learning-based financial classification using a trained Decision Tree model.
- Logistic Regression model evaluation for comparison.

### Module 4 – Technical Analysis & Stock Forecasting Agent

Analyzes historical market prices and identifies technical trends.

Features:
- Historical price movement analysis.
- Simple Moving Averages (SMA).
- Exponential Moving Averages (EMA).
- Relative Strength Index (RSI).
- Moving Average Convergence Divergence (MACD).
- Historical volatility calculation.
- Upward, Downward, and Sideways/Mixed trend identification.
- Machine learning-based price forecasting using an Extra Trees model.
- Multiple forecasting horizons.
- Historical and forecast price visualization.
- Daily prediction results and trend explanations.

### Module 5 – News & Sentiment Analysis Agent

Analyzes company-related financial news and official announcements.

Features:
- Financial news retrieval.
- Company announcement and regulatory filing analysis.
- News filtering based on company relevance and publication date.
- Identification of earnings announcements.
- Acquisition and merger detection.
- Regulatory development identification.
- News sentiment classification: Positive, Negative, Neutral, and Mixed.
- Event summaries with publication dates and source links.
- Duplicate news detection.
- Conflicting information identification.
- Source and evidence quality assessment.
- Machine learning-based sentiment classification using TF-IDF and SGDClassifier.

### Module 6 – Risk Analysis Agent

Evaluates potential risks by combining market history and findings from the other research agents.

Features:
- Historical volatility analysis.
- Annualized volatility calculation.
- Rolling volatility analysis.
- Maximum drawdown calculation.
- Identification of historical peak and trough values.
- Financial risk identification.
- Business, sector, and regulatory risk identification.
- Detection of conflicting findings between research agents.
- Identification of missing, outdated, or insufficient information.
- Alternative investment scenario analysis.
- Evidence-based Positive, Negative, and Neutral scenarios.
- Overall risk classification: Low, Moderate, High, or Insufficient Data.
- Explanation of risk factors and analytical limitations.

### Module 7 – Multi-Agent Workflow & LangGraph Supervisor

Coordinates the individual research agents and generates consolidated research reports.

Features:
- Individual-agent and multi-agent research execution.
- LangGraph-based supervisor workflow.
- Request validation and research planning.
- Concurrent execution of independent research agents.
- Dependency-aware Risk Analysis execution.
- Agent output collection and validation.
- Configurable retry handling for transient failures.
- Individual agent retry without discarding successful reports.
- Additional agent execution for existing research sessions.
- Cross-agent findings and conflict review.
- Consolidated nine-section final research report.
- Live research execution status.
- Workflow progress tracking and node-level execution information.
- Persistent research sessions and history.
- Completed, Partially Completed, Failed, In Progress, and Not Started statuses.

## Technology Stack

### Frontend
- React
- Vite
- JavaScript
- CSS

### Backend
- Python
- FastAPI
- SQLAlchemy
- Uvicorn

### Database
- PostgreSQL
- Alembic for database migrations

### Authentication
- JWT
- Google Identity Services
- Secure HTTP-only cookies

### Machine Learning & Data Analysis
- Scikit-learn
- Pandas
- NumPy
- Joblib
- TF-IDF Vectorization
- Decision Tree Classifier
- Logistic Regression
- SGDClassifier
- Extra Trees model

### Multi-Agent Orchestration
- LangGraph
- State-based workflow orchestration
- Concurrent agent execution
- Conditional workflow routing
- Retry and result-validation handling

### Financial Data & News Sources
- Yahoo Finance
- Yahoo Finance News
- Google News RSS
- SEC EDGAR filings
- BSE and NSE company announcements

## System Architecture

The platform consists of seven major modules working together.

1. **User Management:** Handles authentication, preferences, watchlists, and research history.
2. **Market Data:** Retrieves stock information and historical market data.
3. **Fundamental Analysis:** Evaluates company financial health.
4. **Technical Analysis:** Identifies market trends and generates forecasts.
5. **News & Sentiment:** Analyzes financial news and company announcements.
6. **Risk Analysis:** Evaluates historical, financial, and information-related risks.
7. **Supervisor Workflow:** Coordinates research agents and generates consolidated reports.

The LangGraph supervisor manages the research workflow, while individual agents perform their specialized analysis.

## Project Structure

```text
Multi_Agent_Stock_Research_Analyst/
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   └── ...
│   │
│   ├── data/
│   ├── ml_models/
│   ├── migrations/
│   ├── tests/
│   ├── requirements.txt
│   └── .env.example
│
├── frontend/
│   ├── src/
│   ├── public/
│   ├── package.json
│   └── .env.example
│
├── docker-compose.yml
├── run_backend.bat
├── .gitignore
└── README.md
```

*Note: The directory tree is a high-level representation. Individual files and subdirectories may vary with the implementation.*

## Installation and Setup

### Prerequisites

- Python 3.10 or later
- Node.js and npm
- PostgreSQL
- Git

### 1. Clone the Repository

```bash
git clone -b Cellcia https://github.com/springboardmentor23232a-eng/AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research.git

cd AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research
```

### 2. Backend Setup

Navigate to the backend directory:

```bash
cd backend
```

Create a Python virtual environment:

```bash
python -m venv .venv
```

Activate the environment.

**Windows PowerShell:**

```powershell
.\.venv\Scripts\Activate.ps1
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Configure the backend environment variables using `.env.example` as a reference.

Ensure PostgreSQL is running and the database connection settings are correctly configured.

Start the backend server:

```bash
python -m uvicorn app.main:app --reload
```

Backend:

http://localhost:8000

API documentation:

http://localhost:8000/docs

### 3. Frontend Setup

Open another terminal and navigate to the frontend directory:

```bash
cd frontend
```

Install dependencies:

```bash
npm install
```

Configure the frontend environment variables using `.env.example` as a reference.

Start the frontend development server:

```bash
npm run dev
```

Frontend:

http://localhost:5173

## Security

- Password hashing.
- JWT-based authentication.
- Secure HTTP-only authentication cookies.
- CSRF protection.
- User-specific data access and isolation.
- Environment-based configuration.
- Sensitive environment files excluded from version control.

## Development Status

| Module | Description | Status |
|---|---|---|
| Module 1 | User Management & Research Workspace | Completed |
| Module 2 | Market Data Retrieval & Stock Management | Completed |
| Module 3 | Fundamental Analysis Agent | Completed |
| Module 4 | Technical Analysis & Forecasting Agent | Completed |
| Module 5 | News & Sentiment Analysis Agent | Completed |
| Module 6 | Risk Analysis Agent | Implemented |
| Module 7 | Multi-Agent Workflow & LangGraph Supervisor | Implemented |

## Important Notes

- Market data availability depends on the external data providers and supported exchanges.
- Machine learning predictions are estimates based on historical data and selected features.
- Stock market movements are influenced by many factors that cannot be fully captured by historical models.
- News sentiment classifications and extracted information may contain inaccuracies.
- Risk assessments depend on the availability, quality, and freshness of the underlying data.
- EquityLens is a stock research and decision-support platform, not a financial advisory service or a guarantee of investment returns.

## Contributors

Developed as part of the **Infosys Springboard AI Internship Project** – AI-Powered Multi-Agent System for Market Analysis and Research.

## License

Refer to the `LICENSE` file for licensing information.
