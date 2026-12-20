# AI-Powered Multi-Agent System for Market Analysis and Research

## Project Overview

The AI-Powered Multi-Agent System for Market Analysis and Research is a web-based stock research platform that integrates machine learning, financial market data, and multiple specialized analysis agents to support informed investment research.

The application combines a React frontend with a FastAPI backend to provide fundamental analysis, technical analysis, news sentiment analysis, company research, and stock market information through a unified interface.

## Key Features

- **User Authentication:** User registration, login, and Google authentication.
- **Stock Market Data:** Stock information and historical price data retrieval.
- **Company Research:** Company profiles, financial information, and stock details.
- **Fundamental Analysis:** Analysis of company financial information using a trained machine learning model.
- **Technical Analysis:** Technical indicators, market conditions, and short-term and medium-term forecasts.
- **News Sentiment Analysis:** Analysis of financial news using a trained sentiment classification model.
- **Interactive Charts:** Visualization of technical analysis results.
- **Watchlists:** Creation and management of saved stocks.
- **Research Workspace:** Organization of stock research activities.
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
│   │   ├── conditions.py
│   │   └── Technical_Analysis_Training.ipynb
│   ├── news_agent/
│   │   ├── evaluation/
│   │   ├── analysis.py
│   │   ├── router.py
│   │   ├── sources.py
│   │   ├── storage.py
│   │   ├── sentiment.joblib
│   │   └── News_Sentiment_Training.ipynb
│   ├── main.py
│   ├── auth.py
│   ├── company.py
│   ├── database.py
│   ├── market_data.py
│   ├── provenance.py
│   ├── technical.py
│   └── requirements.txt
├── frontend/
│   ├── public/
│   ├── src/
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
```

### Backend Setup

Create and activate a Python virtual environment:

```bash
python -m venv venv
venv\Scripts\activate
```

Install dependencies from the repository root:

```bash
pip install -r requirements.txt
```

Configure the required environment variables locally before starting the backend.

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

Open the local URL displayed by Vite.

## Trained Models

The repository includes trained machine learning models for the analysis agents.

| Agent | Model |
|---|---|
| Fundamental Analysis | fundamental_knn.joblib |
| Technical Analysis | short_term_model.joblib |
| Technical Analysis | medium_term_model.joblib |
| News Sentiment Analysis | sentiment.joblib |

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

Environment variables, API credentials, virtual environments, and local dependencies should not be committed to the repository.

## Future Enhancements

- Improved forecasting accuracy
- Expanded financial news coverage
- Enhanced research visualizations
- Improved integration between analysis agents
- Additional risk assessment capabilities

## Disclaimer

This project is developed for educational and research purposes. The analysis and predictions generated by the system do not constitute financial or investment advice. Stock market predictions are subject to uncertainty and market risks.
