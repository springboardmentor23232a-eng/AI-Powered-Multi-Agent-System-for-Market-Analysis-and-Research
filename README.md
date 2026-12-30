# 📈 Multi-Agent Stock Research Analyst

**An AI-powered multi-agent platform for stock market research and analysis.**

Built using **React, FastAPI, and LangGraph**, this application coordinates multiple AI agents to collect, analyze, and summarize stock market information.

> **Disclaimer:** This application is designed for research and educational purposes only. It does not provide financial or investment advice.

---

## 🚀 Project Setup

### 1. Build the Project

Build the complete project using all four milestones:

```bash
python assemble.py
```

To build only Milestones 1 and 2 (Week 4 Review):

```bash
python assemble.py 2
```

The assembled project will be available in the `./project` directory.

---

## ⚙️ Installation & Running

Navigate to the assembled project directory:

```bash
cd project
```

### 2. Backend Setup (FastAPI)

Open the first terminal and execute:

```bash
cd backend
```

Create and activate a virtual environment.

**Windows:**
```bash
python -m venv .venv
.venv\Scripts\activate
```

**Linux / macOS:**
```bash
python -m venv .venv
source .venv/bin/activate
```

Install the required dependencies:

```bash
pip install -r requirements-dev.txt
```

Configure environment variables:

```bash
copy ..\.env.example .env
```

For Linux / macOS:

```bash
cp ../.env.example .env
```

Open the `.env` file and configure your `JWT_SECRET`.

Start the backend server:

```bash
uvicorn app.main:app --reload
```

**Backend URL:** http://localhost:8000

**API Documentation:** http://localhost:8000/docs

---

### 3. Frontend Setup (React)

Open a second terminal:

```bash
cd project/frontend
```

Install frontend dependencies:

```bash
npm install
```

Start the development server:

```bash
npm run dev
```

**Frontend URL:** http://localhost:5173

---

## 🤖 Optional: Local LLM Integration

This project supports Ollama for local language model integration.

Install the Qwen 2.5 model:

```bash
ollama pull qwen2.5:7b
```

The local LLM is optional.

Without Ollama, the application continues to operate using its rule-based summary generation.

**Note:** The LLM is used for agent selection and summary generation. Generated summaries are checked to reject numbers that are not present in the research findings. Manual verification of wording is still necessary.

---

## 🧪 Offline Demo Mode

To run the application with synthetic sample data, configure:

```env
DATA_PROVIDER=sample
```

This mode is useful for:

- Testing application functionality.
- Demonstrating the multi-agent workflow.
- Evaluating the frontend and backend integration.

⚠️ Sample data is synthetic and must never be treated as actual market research results.

---

## 🧩 Testing & Evaluation

Run backend tests:

```bash
cd backend
python -m pytest -q
```

Evaluate stock research results:

```bash
python eval/evaluate.py --tickers TCS INFY RELIANCE --market NSE
```

Calculate evaluation scores after completing `citation_review.csv`:

```bash
python eval/evaluate.py --score
```

---

## 🐳 Docker Deployment

The project supports Docker-based deployment with PostgreSQL.

Create your environment configuration:

```bash
copy .env.example .env
```

Update the `.env` file with:

```env
JWT_SECRET=your_secure_secret
POSTGRES_PASSWORD=your_secure_password
```

Build and start the containers:

```bash
docker compose up --build
```

Access the application:

**Application URL:** http://localhost:8080

---

## ☁️ Deployment

The application can be deployed using:

- **Vercel:** For frontend hosting.
- **Backend hosting:** Deploy FastAPI using a suitable Python hosting platform or your own server.
- **Docker:** Deploy the complete application on a virtual machine.

For Vercel deployment instructions, refer to:

```text
DEPLOY.md
```

For self-hosted deployment, run Docker Compose on a VM and configure a TLS reverse proxy such as Caddy.

Set the production CORS configuration:

```env
CORS_ORIGINS=https://your.domain
```

---

## ⚠️ Known Limitations

1. Yahoo Finance through `yfinance` is unofficial and may experience rate limits or service interruptions.
2. Official company announcements are currently supported only through US SEC EDGAR.
3. NSE and BSE company announcements are not currently fetched.
4. Industry and economic indicator data are not directly collected.
5. Chart pattern detection is based on rule-based indicators such as Moving Averages, MACD, and RSI.
6. Financial ratios use annual statements rather than trailing twelve-month data.
7. Citation accuracy requires manual verification.
8. Login rate limiting and database migrations are not currently implemented.

---

## 🛠️ Technology Stack

| Component | Technology |
|---|---|
| Frontend | React |
| Backend | FastAPI |
| AI Orchestration | LangGraph |
| Local LLM | Ollama – Qwen 2.5 |
| Database | PostgreSQL |
| Deployment | Docker, Vercel |
| Testing | Pytest |

---

## 🎯 Project Objective

To develop an intelligent multi-agent stock research platform that automates the collection, analysis, and summarization of financial information.

The platform aims to make stock research more structured, accessible, and efficient while maintaining transparency through research findings and citations.

**Research Support Only – Not Investment Advice.**
