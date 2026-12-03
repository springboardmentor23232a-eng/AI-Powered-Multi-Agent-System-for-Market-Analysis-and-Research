-- Table definitions exported from backend/app.db (structure only, no data).

CREATE TABLE agent_results (
	result_id INTEGER NOT NULL, 
	task_id INTEGER NOT NULL, 
	agent_name VARCHAR(50) NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	output_json JSON, 
	error_message TEXT, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (result_id), 
	FOREIGN KEY(task_id) REFERENCES research_tasks (task_id) ON DELETE CASCADE
);

CREATE TABLE research_reports (
	report_id INTEGER NOT NULL, 
	task_id INTEGER NOT NULL, 
	report_content TEXT NOT NULL, 
	summary TEXT, 
	limitations TEXT, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (report_id), 
	UNIQUE (task_id), 
	FOREIGN KEY(task_id) REFERENCES research_tasks (task_id) ON DELETE CASCADE
);

CREATE TABLE research_tasks (
	task_id INTEGER NOT NULL, 
	user_id INTEGER NOT NULL, 
	ticker VARCHAR(20) NOT NULL, 
	company_name VARCHAR(200), 
	market VARCHAR(10) NOT NULL, 
	requested_period VARCHAR(10) NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	created_at DATETIME NOT NULL, 
	completed_at DATETIME, 
	PRIMARY KEY (task_id), 
	FOREIGN KEY(user_id) REFERENCES users (user_id) ON DELETE CASCADE
);

CREATE TABLE saved_stocks (
	saved_stock_id INTEGER NOT NULL, 
	user_id INTEGER NOT NULL, 
	ticker VARCHAR(20) NOT NULL, 
	company_name VARCHAR(200), 
	market VARCHAR(10), 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (saved_stock_id), 
	CONSTRAINT uq_saved_user_ticker UNIQUE (user_id, ticker), 
	FOREIGN KEY(user_id) REFERENCES users (user_id) ON DELETE CASCADE
);

CREATE TABLE source_documents (
	source_id INTEGER NOT NULL, 
	task_id INTEGER NOT NULL, 
	source_type VARCHAR(30) NOT NULL, 
	title VARCHAR(500), 
	source_url VARCHAR(1000), 
	published_at DATETIME, 
	retrieved_at DATETIME NOT NULL, 
	content_hash VARCHAR(64), 
	PRIMARY KEY (source_id), 
	FOREIGN KEY(task_id) REFERENCES research_tasks (task_id) ON DELETE CASCADE
);

CREATE TABLE user_preferences (
	user_id INTEGER NOT NULL, 
	market VARCHAR(10) NOT NULL, 
	analysis_period VARCHAR(10) NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (user_id), 
	FOREIGN KEY(user_id) REFERENCES users (user_id) ON DELETE CASCADE
);

CREATE TABLE users (
	user_id INTEGER NOT NULL, 
	full_name VARCHAR(100) NOT NULL, 
	email VARCHAR(255) NOT NULL, 
	password_hash VARCHAR(255) NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (user_id)
);

CREATE INDEX ix_agent_results_task_id ON agent_results (task_id);

CREATE INDEX ix_research_tasks_status ON research_tasks (status);

CREATE INDEX ix_research_tasks_user_id ON research_tasks (user_id);

CREATE INDEX ix_saved_stocks_user_id ON saved_stocks (user_id);

CREATE INDEX ix_source_documents_task_id ON source_documents (task_id);

CREATE INDEX ix_tasks_user_created ON research_tasks (user_id, created_at);

CREATE UNIQUE INDEX ix_users_email ON users (email);
