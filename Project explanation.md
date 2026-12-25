### &#x20;            **EXPLANATION ABOUT INTERNSHIP: Multi-Agent Stock Research Analyst**



#### **Module-1:**

#### 1\. Purpose:



This is a web-based stock research platform. Users can search listed companies, view validated historical market data, and save stocks and research requests under a private account. This phase builds the data and user-interface foundation. The AI-agent analysis is a later module and is not implemented yet.



##### 2\. Architecture:



The system has three layers:



##### Layer	                     Technology	                      Role

Frontend	                React, Tailwind CSS, Recharts, React Router, Axios	Dashboard, charts, navigation

Backend	                                        FastAPI (Python)	                REST API, authentication, data validation

Database	                SQLite (Colab) / PostgreSQL (Docker)	                Users, watchlists, research requests, stored prices, audit log



The browser sends requests through Axios to the FastAPI REST API. The API reads from the database and, when needed, from Yahoo Finance.



###### 3\. Data sources:

Yahoo Finance (yfinance): the live source for search, historical prices (OHLCV), company profiles and financial statements. Every fetched price series is saved to the database.

Kaggle dataset (NIFTY-50): a historical dataset loaded into the same price table. It is used only as a fallback when Yahoo Finance is unreachable, and the interface labels it as stored data.

No prices, statements or reports are generated or estimated.

4\. Authentication and privacy

Users register and log in. Passwords are hashed with bcrypt and never stored in plain text.

On login the server issues a JWT (JSON Web Token). The frontend attaches it to every protected request, and the server rejects requests without a valid token.

Each database query is filtered by the logged-in user's ID. A user cannot see or delete another user's watchlist, preferences or research history.

5\. Data validation



Before any price data is shown or stored, the backend checks for:



Missing values

Duplicate dates

Inconsistent rows (for example, High below Low, or negative prices)



Invalid rows are removed and the counts are reported to the user. Each retrieval is also recorded in an audit table with source, timestamp, row counts, warnings and a content hash, which keeps the data traceable.



6\. Main features

Dashboard: summary cards for saved stocks, research requests, preferred market and period, and a market overview built only from real retrieved data.

Stock search and details: search by name or ticker, then view an interactive price chart, an OHLCV table, the company profile and financial statements, along with the data source, retrieval time and data-quality warnings.

Watchlist: save and remove stocks.

Research history: status labels (Pending, Processing, Completed, Failed). The "Open report" button appears only when a report actually exists.

Preferences: default market and analysis period.

Dark/light mode and a responsive layout.

7\. Deployment



The project runs with Docker Compose (database, backend and frontend as three containers) and also as a single Colab notebook for demonstration.



8\. Scope and next step



In this phase, a "Completed" research request means data was collected and validated, not that an analysis was produced. The next milestone adds financial ratios, technical indicators and the individual AI agents. Their reports will be saved to the research reports table, and the same "Open report" button will then display them.



A question your mentor may ask: why store Yahoo data in a database at all? Storing it gives a fallback when the API is down, an audit trail, and a base for the later agents to analyse without refetching.



Just give full form of NSE, BSE, NASDAQ, NYSE



NSE: National Stock Exchange of India

BSE: Bombay Stock Exchange (now officially BSE Limited)

NASDAQ: National Association of Securities Dealers Automated Quotations

NYSE: New York Stock Exchange

