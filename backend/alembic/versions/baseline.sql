
CREATE TABLE organizations (
	id UUID NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	slug VARCHAR(120) NOT NULL, 
	monthly_budget_usd NUMERIC(14, 2) NOT NULL, 
	mode VARCHAR(20) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_org_mode CHECK (mode IN ('simulation', 'live')), 
	UNIQUE (slug)
)


-- next

CREATE TABLE cloud_accounts (
	id UUID NOT NULL, 
	org_id UUID NOT NULL, 
	provider VARCHAR(20) NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	account_ref VARCHAR(128) NOT NULL, 
	mode VARCHAR(20) NOT NULL, 
	encrypted_credentials TEXT, 
	read_role_arn VARCHAR(255), 
	exec_role_arn VARCHAR(255), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_cloud_accounts_org_id UNIQUE (org_id, id), 
	CONSTRAINT ck_cloud_provider CHECK (provider IN ('aws', 'azure', 'gcp')), 
	CONSTRAINT ck_cloud_mode CHECK (mode IN ('simulation', 'live')), 
	FOREIGN KEY(org_id) REFERENCES organizations (id) ON DELETE CASCADE
)


-- next
CREATE INDEX ix_cloud_accounts_org_id ON cloud_accounts (org_id)
-- next

CREATE TABLE users (
	id UUID NOT NULL, 
	org_id UUID NOT NULL, 
	email VARCHAR(255) NOT NULL, 
	full_name VARCHAR(160) NOT NULL, 
	verified BOOLEAN NOT NULL, 
	action_hash VARCHAR(64), 
	action_kind VARCHAR(12), 
	action_expiry TIMESTAMP WITH TIME ZONE, 
	password_hash TEXT NOT NULL, 
	role VARCHAR(32) NOT NULL, 
	is_active BOOLEAN NOT NULL, 
	mfa_enabled BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_users_org_id UNIQUE (org_id, id), 
	CONSTRAINT uq_users_email UNIQUE (org_id, email), 
	CONSTRAINT ck_users_role CHECK (role IN ('viewer', 'analyst','cloud_admin','org_admin','owner')), 
	FOREIGN KEY(org_id) REFERENCES organizations (id) ON DELETE CASCADE
)


-- next
CREATE INDEX ix_users_org_id ON users (org_id)
-- next

CREATE TABLE analysis_runs (
	id UUID NOT NULL, 
	org_id UUID NOT NULL, 
	cloud_account_id UUID NOT NULL, 
	triggered_by_user_id UUID, 
	status VARCHAR(32) NOT NULL, 
	data_source VARCHAR(24) NOT NULL, 
	unified_summary JSONB NOT NULL, 
	started_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	completed_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_analysis_runs_org_id UNIQUE (org_id, id), 
	CONSTRAINT fk_runs_org_account FOREIGN KEY(org_id, cloud_account_id) REFERENCES cloud_accounts (org_id, id) ON DELETE CASCADE, 
	CONSTRAINT fk_runs_org_user FOREIGN KEY(org_id, triggered_by_user_id) REFERENCES users (org_id, id) ON DELETE RESTRICT, 
	FOREIGN KEY(org_id) REFERENCES organizations (id) ON DELETE CASCADE
)


-- next
CREATE INDEX ix_analysis_runs_cloud_account_id ON analysis_runs (cloud_account_id)
-- next
CREATE INDEX ix_analysis_runs_org_id ON analysis_runs (org_id)
-- next

CREATE TABLE audit_logs (
	id UUID NOT NULL, 
	org_id UUID NOT NULL, 
	actor_user_id UUID, 
	event_type VARCHAR(80) NOT NULL, 
	entity_type VARCHAR(80), 
	entity_id UUID, 
	ip_address VARCHAR(64), 
	metadata JSONB NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(org_id, actor_user_id) REFERENCES users (org_id, id) ON DELETE RESTRICT, 
	FOREIGN KEY(org_id) REFERENCES organizations (id) ON DELETE CASCADE
)


-- next
CREATE INDEX ix_audit_logs_event_type ON audit_logs (event_type)
-- next
CREATE INDEX ix_audit_logs_org_id ON audit_logs (org_id)
-- next

CREATE TABLE billing_records (
	id UUID NOT NULL, 
	org_id UUID NOT NULL, 
	cloud_account_id UUID NOT NULL, 
	usage_date DATE NOT NULL, 
	service_name VARCHAR(120) NOT NULL, 
	cost_usd NUMERIC(12, 4) NOT NULL, 
	data_source VARCHAR(24) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_billing_org_id UNIQUE (org_id, id), 
	CONSTRAINT fk_billing_org_account FOREIGN KEY(org_id, cloud_account_id) REFERENCES cloud_accounts (org_id, id) ON DELETE CASCADE, 
	FOREIGN KEY(org_id) REFERENCES organizations (id) ON DELETE CASCADE
)


-- next
CREATE INDEX ix_billing_records_org_id ON billing_records (org_id)
-- next
CREATE INDEX ix_billing_records_cloud_account_id ON billing_records (cloud_account_id)
-- next
CREATE INDEX ix_billing_records_usage_date ON billing_records (usage_date)
-- next

CREATE TABLE mfa_factors (
	id UUID NOT NULL, 
	org_id UUID NOT NULL, 
	user_id UUID NOT NULL, 
	totp_secret_encrypted TEXT NOT NULL, 
	last_step INTEGER, 
	recovery_hashes JSONB NOT NULL, 
	verified_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT fk_mfa_org_user FOREIGN KEY(org_id, user_id) REFERENCES users (org_id, id) ON DELETE CASCADE, 
	CONSTRAINT uq_mfa_org_user UNIQUE (org_id, user_id), 
	FOREIGN KEY(org_id) REFERENCES organizations (id) ON DELETE CASCADE
)


-- next
CREATE INDEX ix_mfa_factors_org_id ON mfa_factors (org_id)
-- next

CREATE TABLE reports (
	id UUID NOT NULL, 
	org_id UUID NOT NULL, 
	created_by_user_id UUID, 
	title VARCHAR(200) NOT NULL, 
	storage_key VARCHAR(255) NOT NULL, 
	data_source VARCHAR(24) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT fk_reports_org_user FOREIGN KEY(org_id, created_by_user_id) REFERENCES users (org_id, id) ON DELETE RESTRICT, 
	FOREIGN KEY(org_id) REFERENCES organizations (id) ON DELETE CASCADE, 
	UNIQUE (storage_key)
)


-- next
CREATE INDEX ix_reports_org_id ON reports (org_id)
-- next

CREATE TABLE resources (
	id UUID NOT NULL, 
	org_id UUID NOT NULL, 
	cloud_account_id UUID NOT NULL, 
	external_id VARCHAR(128) NOT NULL, 
	resource_type VARCHAR(64) NOT NULL, 
	instance_type VARCHAR(64), 
	region VARCHAR(64) NOT NULL, 
	state VARCHAR(32) NOT NULL, 
	monthly_cost_usd NUMERIC(12, 2) NOT NULL, 
	tags JSONB NOT NULL, 
	utilization_summary JSONB NOT NULL, 
	data_source VARCHAR(24) NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_resources_org_id UNIQUE (org_id, id), 
	CONSTRAINT fk_resources_org_account FOREIGN KEY(org_id, cloud_account_id) REFERENCES cloud_accounts (org_id, id) ON DELETE CASCADE, 
	FOREIGN KEY(org_id) REFERENCES organizations (id) ON DELETE CASCADE
)


-- next
CREATE INDEX ix_resources_org_id ON resources (org_id)
-- next
CREATE INDEX ix_resources_cloud_account_id ON resources (cloud_account_id)
-- next

CREATE TABLE sessions (
	id UUID NOT NULL, 
	org_id UUID NOT NULL, 
	user_id UUID NOT NULL, 
	last_seen TIMESTAMP WITH TIME ZONE NOT NULL, 
	token_hash VARCHAR(64) NOT NULL, 
	csrf_token_hash VARCHAR(64) NOT NULL, 
	mfa_verified BOOLEAN NOT NULL, 
	ip_address VARCHAR(64), 
	user_agent VARCHAR(255), 
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	revoked_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT fk_sessions_org_user FOREIGN KEY(org_id, user_id) REFERENCES users (org_id, id) ON DELETE CASCADE, 
	CONSTRAINT uq_sessions_token_hash UNIQUE (token_hash), 
	FOREIGN KEY(org_id) REFERENCES organizations (id) ON DELETE CASCADE
)


-- next
CREATE INDEX ix_sessions_user_id ON sessions (user_id)
-- next
CREATE INDEX ix_sessions_org_id ON sessions (org_id)
-- next

CREATE TABLE agent_run_logs (
	id UUID NOT NULL, 
	org_id UUID NOT NULL, 
	analysis_run_id UUID NOT NULL, 
	agent_name VARCHAR(80) NOT NULL, 
	status VARCHAR(32) NOT NULL, 
	llm_mode VARCHAR(24) NOT NULL, 
	input_summary JSONB NOT NULL, 
	output_payload JSONB NOT NULL, 
	latency_ms INTEGER NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT fk_agent_logs_org_run FOREIGN KEY(org_id, analysis_run_id) REFERENCES analysis_runs (org_id, id) ON DELETE CASCADE, 
	FOREIGN KEY(org_id) REFERENCES organizations (id) ON DELETE CASCADE
)


-- next
CREATE INDEX ix_agent_run_logs_analysis_run_id ON agent_run_logs (analysis_run_id)
-- next
CREATE INDEX ix_agent_run_logs_org_id ON agent_run_logs (org_id)
-- next

CREATE TABLE recommendations (
	id UUID NOT NULL, 
	org_id UUID NOT NULL, 
	analysis_run_id UUID NOT NULL, 
	resource_id UUID, 
	action_type VARCHAR(64) NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	estimated_monthly_savings_usd NUMERIC(12, 2) NOT NULL, 
	verified_monthly_savings_usd NUMERIC(12, 2), 
	risk_level VARCHAR(16) NOT NULL, 
	performance_impact VARCHAR(200) NOT NULL, 
	reasoning TEXT NOT NULL, 
	evidence JSONB NOT NULL, 
	proposed_action_payload JSONB NOT NULL, 
	status VARCHAR(32) NOT NULL, 
	data_source VARCHAR(24) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_recommendations_org_id UNIQUE (org_id, id), 
	CONSTRAINT fk_recs_org_run FOREIGN KEY(org_id, analysis_run_id) REFERENCES analysis_runs (org_id, id) ON DELETE CASCADE, 
	CONSTRAINT fk_recs_org_resource FOREIGN KEY(org_id, resource_id) REFERENCES resources (org_id, id) ON DELETE RESTRICT, 
	CONSTRAINT ck_rec_status CHECK (status IN ('pending_approval', 'approved', 'rejected', 'executed', 'blocked', 'failed')), 
	CONSTRAINT ck_rec_risk CHECK (risk_level IN ('low', 'medium', 'high')), 
	FOREIGN KEY(org_id) REFERENCES organizations (id) ON DELETE CASCADE
)


-- next
CREATE INDEX ix_recommendations_analysis_run_id ON recommendations (analysis_run_id)
-- next
CREATE INDEX ix_recommendations_org_id ON recommendations (org_id)
-- next

CREATE TABLE approval_decisions (
	id UUID NOT NULL, 
	org_id UUID NOT NULL, 
	recommendation_id UUID NOT NULL, 
	decided_by_user_id UUID NOT NULL, 
	decision VARCHAR(20) NOT NULL, 
	comment TEXT, 
	decided_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT fk_approvals_org_rec FOREIGN KEY(org_id, recommendation_id) REFERENCES recommendations (org_id, id) ON DELETE CASCADE, 
	CONSTRAINT fk_approvals_org_user FOREIGN KEY(org_id, decided_by_user_id) REFERENCES users (org_id, id) ON DELETE RESTRICT, 
	CONSTRAINT ck_approval_decision CHECK (decision IN ('approved', 'rejected')), 
	FOREIGN KEY(org_id) REFERENCES organizations (id) ON DELETE CASCADE
)


-- next
CREATE INDEX ix_approval_decisions_org_id ON approval_decisions (org_id)
-- next
CREATE INDEX ix_approval_decisions_recommendation_id ON approval_decisions (recommendation_id)
-- next

CREATE TABLE execution_logs (
	id UUID NOT NULL, 
	org_id UUID NOT NULL, 
	recommendation_id UUID NOT NULL, 
	mode VARCHAR(20) NOT NULL, 
	status VARCHAR(32) NOT NULL, 
	pre_check_result JSONB NOT NULL, 
	verification_result JSONB NOT NULL, 
	executed_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT fk_exec_org_rec FOREIGN KEY(org_id, recommendation_id) REFERENCES recommendations (org_id, id) ON DELETE CASCADE, 
	FOREIGN KEY(org_id) REFERENCES organizations (id) ON DELETE CASCADE
)


-- next
CREATE INDEX ix_execution_logs_recommendation_id ON execution_logs (recommendation_id)
-- next
CREATE INDEX ix_execution_logs_org_id ON execution_logs (org_id)