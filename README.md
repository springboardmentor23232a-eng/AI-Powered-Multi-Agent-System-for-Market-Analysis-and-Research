# AI-Powered Multi-Agent System for Market Analysis and Research

## Project Overview

The AI-Powered Multi-Agent System for Market Analysis and Research is a web-based stock research platform that integrates machine learning, financial market data, risk assessment, and multiple specialized analysis agents to support informed investment research.

The application combines a React frontend with a FastAPI backend and a LangGraph-based Supervisor to coordinate fundamental analysis, technical analysis, news sentiment analysis, and risk analysis within a unified research platform.

## Key Features

- **User Authentication:** User registration, login, and Google authentication.
- **Stock Market Data:** Stock information and historical price data retrieval.
- **Company Research:** Company profiles, financial information, and stock details.
- **Fundamental Analysis:** Analysis of company financial information using a trained machine learning model.
- **Technical Analysis:** Technical indicators, market conditions, and short-term and medium-term forecasts.
- **News Sentiment Analysis:** Financial news analysis using a trained sentiment classification model.
- **Risk Analysis:** Assessment of price-related and financial risks using market data and supporting research evidence.
- **Supervisor Agent:** Coordination of specialized analysis agents using LangGraph.
- **Result Validation:** Assessment and validation of individual agent outputs.
- **Research Recovery:** Support for resuming pending research tasks.
- **Research Reports:** Generation and download of consolidated research reports.
- **Interactive Charts:** Visualization of technical analysis results.
- **Watchlists:** Creation and management of saved stocks.
- **Research Workspace:** Organization and management of stock research activities.
- **Research History:** Access to previous research activities.
- **Data Provenance:** Tracking external data retrieval operations.

## Multi-Agent Architecture

### 1. Fundamental Analysis Agent

Analyzes company financial information using a trained K-Nearest Neighbors (KNN) model.

Components include:

- Financial data preprocessing
- Financial feature analysis
- Trained fundamental analysis model
- Data cleaning and evaluation reports

### 2. Technical Analysis Agent

Analyzes historical stock price patterns and technical indicators to support stock market research.

Components include:

- Technical indicator calculation
- Feature engineering
- Market condition analysis
- Short-term forecasting (5 trading days)
- Medium-term forecasting (21 trading days)
- Model evaluation and uncertainty coverage analysis

The agent uses pretrained machine learning models for forecasting.

### 3. News Sentiment Analysis Agent

Processes financial news and evaluates market sentiment using a trained sentiment classification model.

Components include:

- Financial news retrieval
- News processing and sentiment classification
- Trained sentiment model
- Evaluation metrics and confusion matrices

### 4. Risk Analysis Agent

Evaluates risks associated with a company's stock using financial information, historical prices, sector information, and supporting research evidence.

Components include:

- Historical price risk analysis
- Financial risk assessment
- Sector-specific risk considerations
- Financial and market evidence collection
- News and official information analysis
- Risk analysis visualization through the frontend

The Risk Evidence module supports the risk assessment process by incorporating relevant financial, market, and news information.

### 5. Supervisor Agent

The Supervisor Agent uses LangGraph to coordinate specialized analysis agents and manage the research workflow.

Its responsibilities include:

- Research request planning
- Agent execution and coordination
- Agent output validation
- Result quality assessment
- Configurable execution attempts
- Research progress tracking
- Pending research task recovery
- Review and summarization of agent outputs
- Consolidated research report generation

## System Architecture

```text
                 React Frontend
                       |
                 FastAPI Backend
                       |
              LangGraph Supervisor
                       |
       +---------------+---------------+
       |               |               |
  Fundamental      Technical         News
    Analysis        Analysis        Sentiment
       |               |               |
       +---------------+---------------+
                       |
                 Risk Analysis
                       |
              Research Evidence
                       |
          Result Validation and Review
                       |
           Consolidated Research Report
```

The diagram represents the conceptual relationship between system components rather than the exact LangGraph execution sequence.

## Technology Stack

### Frontend

- React
- JavaScript
- Vite
- Tailwind CSS
- Axios
- React Router

### Backend

- Python
- FastAPI
- SQLAlchemy
- Pydantic
- Uvicorn
- yfinance
- Pandas
- NumPy

### Multi-Agent Orchestration

- LangGraph
- Graph-based workflow management
- Agent coordination and result validation
- Research state management

### Machine Learning and Evaluation

- Scikit-learn
- Joblib
- SciPy
- Matplotlib
- Jupyter Notebook

### Database

SQLAlchemy-compatible database configured through environment variables.

## Project Structure

```text
AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/
├── backend/
│   ├── fundamental_agent/
│   │   ├── model/
│   │   ├── reports/
│   │   └── preprocess.py
│   ├── technical_agent/
│   │   ├── model_v2/
│   │   ├── reports/
│   │   ├── reports_v2/
│   │   ├── agent.py
│   │   ├── features.py
│   │   ├── indicators.py
│   │   ├── forecast.py
│   │   └── conditions.py
│   ├── news_agent/
│   │   ├── evaluation/
│   │   ├── analysis.py
│   │   ├── router.py
│   │   ├── sources.py
│   │   ├── storage.py
│   │   └── sentiment.joblib
│   ├── main.py
│   ├── auth.py
│   ├── company.py
│   ├── database.py
│   ├── data_quality.py
│   ├── financial_ratios.py
│   ├── fundamental.py
│   ├── historical_analysis.py
│   ├── market_data.py
│   ├── peer_analysis.py
│   ├── provenance.py
│   ├── risk_analysis.py
│   ├── risk_evidence.py
│   ├── supervisor.py
│   ├── schemas.py
│   ├── technical.py
│   ├── watchlists.py
│   ├── workspace.py
│   ├── .env.example
│   └── requirements.txt
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── components/
│   │   │   ├── CompanyDetails.jsx
│   │   │   ├── NewsAnalysis.jsx
│   │   │   ├── TechnicalAnalysis.jsx
│   │   │   ├── TechnicalCharts.jsx
│   │   │   ├── RiskAnalysis.jsx
│   │   │   └── ResearchHistory.jsx
│   │   └── pages/
│   │       └── Watchlists.jsx
│   ├── .env.example
│   ├── package.json
│   └── vite.config.js
├── .gitignore
├── LICENSE
├── README.md
└── requirements.txt
```

## Installation and Setup

### Clone the Repository

```bash
git clone --branch Meagan-Janice-Dsouza https://github.com/springboardmentor23232a-eng/AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research.git

cd AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research
```

### Backend Setup

Create and activate a Python virtual environment on Windows:

```bash
python -m venv venv
venv\Scripts\activate
```

Install dependencies from the repository root:

```bash
pip install -r requirements.txt
```

The backend also contains a separate requirements file with additional development and machine learning dependencies.

Create a local environment configuration using the provided `backend/.env.example` template.

Start the FastAPI server:

```bash
cd backend
uvicorn main:app --reload
```

### Frontend Setup

Open a separate terminal from the repository root:

```bash
cd frontend
npm install
npm run dev
```

Configure the frontend environment variables using the provided `.env.example` template.

Open the local URL displayed by Vite.

## Environment Configuration

### Backend

| Variable | Purpose |
|---|---|
| DATABASE_URL | Database connection configuration |
| SECRET_KEY | Application security configuration |
| GOOGLE_CLIENT_ID | Google authentication configuration |
| COOKIE_SECURE | Secure cookie configuration |
| RESEARCH_MAX_ATTEMPTS | Maximum research execution attempts |

`RESEARCH_MAX_ATTEMPTS` defaults to 2 and is constrained to a range of 1 to 5.

### Frontend

| Variable | Purpose |
|---|---|
| VITE_GOOGLE_CLIENT_ID | Google authentication configuration |

Actual credentials must be configured locally and must not be committed to the repository.

## Risk Analysis and Research API Routes

| Method | Route | Description |
|---|---|---|
| GET | /stocks/{ticker}/risk-analysis | Retrieve stock risk analysis |
| POST | /research/{task_id}/resume | Resume a research task |
| GET | /research/{task_id}/report | Download a research report |

The routes above represent the paths declared by the respective backend routers. Additional prefixes may apply depending on the application configuration.

## Trained Models

The repository includes trained machine learning models for the analysis agents.

| Agent | Model |
|---|---|
| Fundamental Analysis | fundamental_knn.joblib |
| Technical Analysis | short_term_model.joblib |
| Technical Analysis | medium_term_model.joblib |
| News Sentiment Analysis | sentiment.joblib |

The Risk Analysis Agent uses financial and market evidence for risk assessment, while the Supervisor manages research orchestration through LangGraph.

## Datasets and Model Training

The newly added raw and processed training datasets are excluded from the repository to avoid unnecessary repository size and unauthorized redistribution of third-party data.

The datasets used include:

- Historical stock market data
- FinancialPhraseBank sentiment dataset
- Company financial statement data

Users wishing to retrain the models should obtain the required datasets from their original providers in accordance with the applicable licensing terms.

Training notebooks, trained model artifacts, and evaluation reports are provided to document the machine learning workflow.

## Model Evaluation

Model evaluation artifacts include:

- Sentiment classification metrics
- Confusion matrices
- Technical forecasting validation results
- Technical forecasting test results
- Forecast uncertainty coverage
- Fundamental analysis reports

The corresponding reports are available within the individual agent directories.

## Security

- Environment variables and API credentials must not be committed.
- Local environment configuration files should remain private.
- Virtual environments, cached files, and local dependencies should be excluded.
- Research and risk analysis endpoints use authenticated user dependencies.
- Third-party datasets must be handled according to their applicable licensing terms.

## Future Enhancements

- Improved forecasting accuracy
- Expanded financial news coverage
- Enhanced research visualizations
- Improved agent coordination and validation
- Advanced risk assessment methodologies
- Portfolio-level risk analysis
- Enhanced research report customization
- Expanded model evaluation and monitoring

## Disclaimer

This project is developed for educational and research purposes. The analysis, risk assessments, research reports, and predictions generated by the system do not constitute financial or investment advice.

Stock market predictions are subject to uncertainty and market risks.