-- Add database-backed configuration for Prometheus, Alertmanager and Elasticsearch.
-- Safe to run on an existing installation; no existing table or data is modified.

CREATE TABLE IF NOT EXISTS integration_config (
  id BIGINT NOT NULL AUTO_INCREMENT,
  source VARCHAR(32) NOT NULL,
  name VARCHAR(100) NOT NULL,
  base_url VARCHAR(2048) NOT NULL DEFAULT '',
  enabled BOOLEAN NOT NULL DEFAULT FALSE,
  auth_type VARCHAR(16) NOT NULL DEFAULT 'none',
  username VARCHAR(255) NULL,
  credential_ciphertext TEXT NULL,
  verify_tls BOOLEAN NOT NULL DEFAULT TRUE,
  timeout_seconds INT NOT NULL DEFAULT 8,
  last_test_at DATETIME(6) NULL,
  last_test_ok BOOLEAN NULL,
  last_test_latency_ms INT NULL,
  last_test_message TEXT NULL,
  updated_by_id BIGINT NULL,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (id),
  UNIQUE KEY uq_integration_config_source (source),
  KEY ix_integration_config_updated_by (updated_by_id),
  CONSTRAINT fk_integration_config_user FOREIGN KEY (updated_by_id) REFERENCES sys_user (id) ON DELETE SET NULL
) ENGINE=InnoDB;
