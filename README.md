
# 📈 Multi-Agent Stock Research Analyst

### AI-Powered Stock Market Research & Analysis Platform

A modern multi-agent stock research application built using **React, FastAPI, and LangGraph**. It uses multiple AI agents to collect, analyze, and summarize financial market information.

> ⚠️ This project is intended for research and educational purposes only. It does not provide investment or financial advice.

---

## 🚀 Project Setup

### Build the Project

Build all four milestones:

```bash
python assemble.py
```

Build only Milestones 1 and 2:

```bash
python assemble.py 2
```

The completed project will be generated inside the `project` directory.

---

## ⚙️ Installation & Execution

### 1. Backend Setup

Open your terminal:

```bash
cd project/backend
```

Create a virtual environment:

```bash
python -m venv .venv
```

Activate the environment:

**Windows:**
```bash
.venv\Scripts\activate
```

**Linux / macOS:**
```bash
source .venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements-dev.txt
```

Create the environment file:

**Windows:**
```bash
copy ..\.env.example .env
```

**Linux / macOS:**
```bash
cp ../.env.example .env
```

Configure your `JWT_SECRET` inside `.env`.

Start the backend:

```bash
uvicorn app.main:app --reload
```

Backend: http://localhost:8000

API Documentation: http://localhost:8000/docs

---

### 2. Frontend Setup

Open a second terminal:

```bash
cd project/frontend
```

Install dependencies:

```bash
npm install
```

Start the frontend:

```bash
npm run dev
```

Frontend: http://localhost:5173

---

## 🤖 Local LLM Integration (Optional)

Install Ollama and download the Qwen model:

```bash
ollama pull qwen2.5:7b
```

The application works without Ollama using its built-in rule-based summary generation.

---

## 🧪 Offline Demo Mode

Enable synthetic sample data by adding this to `.env`:

```env
DATA_PROVIDER=sample
```

Useful for testing and demonstrations.

**Note:** Synthetic data must not be treated as actual market results.

---

## 🧩 Testing & Evaluation

Run backend tests:

```bash
cd backend
python -m pytest -q
```

Evaluate stock research:

```bash
python eval/evaluate.py --tickers TCS INFY RELIANCE --market NSE
```

Calculate evaluation scores:

```bash
python eval/evaluate.py --score
```

---

## 🐳 Docker Deployment

Configure environment variables in `.env`:

```env
JWT_SECRET=your_secure_secret
POSTGRES_PASSWORD=your_secure_password
```

Build and start the application:

```bash
docker compose up --build
```

Application: http://localhost:8080

---

## ☁️ Deployment

The application supports deployment using:

- **Frontend:** Vercel
- **Backend:** Python-compatible hosting platform
- **Database:** PostgreSQL
- **Containerization:** Docker

For detailed Vercel deployment instructions, refer to `DEPLOY.md`.

---

## 🛠️ Technology Stack

| Technology | Purpose |
|---|---|
| React | Frontend Development |
| FastAPI | Backend API |
| LangGraph | Multi-Agent Orchestration |
| Ollama | Local LLM Integration |
| PostgreSQL | Database |
| Docker | Containerization |
| Pytest | Testing |

---

## ⚠️ Known Limitations

- Yahoo Finance through yfinance is unofficial and may be rate-limited.
- SEC EDGAR announcements are currently limited to US companies.
- NSE/BSE announcements are not fetched.
- Sector and economic indicator data are not directly collected.
- Chart patterns use rule-based indicators.
- Financial ratios use annual statements.
- Citation accuracy requires manual verification.
- Login rate limiting and database migrations are not implemented.

---

## 🎯 Project Objective

To build an intelligent multi-agent stock research platform that automates financial data collection, analysis, and reporting.

The system aims to provide structured research insights through multiple specialized AI agents while maintaining transparency and traceability.

---

**Multi-Agent Stock Research Analyst**

*Research Support Only – Not Investment Advice.*
