-- AI Smart Inspection - MySQL 8.0 initialization
-- The initial administrator is created by the backend from INITIAL_ADMIN_PASSWORD.
-- Set AUTO_SEED=true for the first startup, then change the password after login.

CREATE DATABASE IF NOT EXISTS ai_inspection
  DEFAULT CHARACTER SET utf8mb4
  DEFAULT COLLATE utf8mb4_0900_ai_ci;
USE ai_inspection;

CREATE TABLE IF NOT EXISTS sys_user (
  id BIGINT NOT NULL AUTO_INCREMENT,
  username VARCHAR(64) NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  display_name VARCHAR(100) NOT NULL,
  role VARCHAR(20) NOT NULL DEFAULT 'viewer',
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  last_login_at DATETIME(6) NULL,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (id),
  UNIQUE KEY uq_sys_user_username (username)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS inspection_template (
  id BIGINT NOT NULL AUTO_INCREMENT,
  code VARCHAR(64) NOT NULL,
  name VARCHAR(120) NOT NULL,
  description TEXT NULL,
  tags JSON NOT NULL,
  enabled BOOLEAN NOT NULL DEFAULT TRUE,
  created_by_id BIGINT NULL,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (id),
  UNIQUE KEY uq_inspection_template_code (code),
  KEY ix_template_created_by (created_by_id),
  CONSTRAINT fk_template_user FOREIGN KEY (created_by_id) REFERENCES sys_user (id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS inspection_rule (
  id BIGINT NOT NULL AUTO_INCREMENT,
  template_id BIGINT NOT NULL,
  name VARCHAR(160) NOT NULL,
  category VARCHAR(64) NOT NULL DEFAULT 'general',
  data_source VARCHAR(32) NOT NULL,
  query TEXT NOT NULL,
  comparison_operator VARCHAR(8) NOT NULL DEFAULT 'gt',
  threshold DECIMAL(18,4) NULL,
  severity VARCHAR(16) NOT NULL DEFAULT 'warning',
  weight INT NOT NULL DEFAULT 10,
  evaluation_window_seconds INT NOT NULL DEFAULT 300,
  aggregation VARCHAR(16) NOT NULL DEFAULT 'max',
  description TEXT NULL,
  suggestion TEXT NULL,
  enabled BOOLEAN NOT NULL DEFAULT TRUE,
  sort_order INT NOT NULL DEFAULT 0,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (id),
  KEY ix_rule_template_sort (template_id, sort_order),
  CONSTRAINT fk_rule_template FOREIGN KEY (template_id) REFERENCES inspection_template (id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS inspection_task (
  id BIGINT NOT NULL AUTO_INCREMENT,
  name VARCHAR(120) NOT NULL,
  description TEXT NULL,
  template_id BIGINT NOT NULL,
  cron_expression VARCHAR(100) NULL,
  schedule_enabled BOOLEAN NOT NULL DEFAULT FALSE,
  timezone VARCHAR(64) NOT NULL DEFAULT 'Asia/Shanghai',
  next_run_at DATETIME(6) NULL,
  last_run_at DATETIME(6) NULL,
  enabled BOOLEAN NOT NULL DEFAULT TRUE,
  created_by_id BIGINT NULL,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (id),
  KEY ix_task_next_run (next_run_at),
  KEY ix_task_template (template_id),
  KEY ix_task_created_by (created_by_id),
  CONSTRAINT fk_task_template FOREIGN KEY (template_id) REFERENCES inspection_template (id) ON DELETE RESTRICT,
  CONSTRAINT fk_task_user FOREIGN KEY (created_by_id) REFERENCES sys_user (id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS inspection_run (
  id BIGINT NOT NULL AUTO_INCREMENT,
  run_no VARCHAR(40) NOT NULL,
  task_id BIGINT NULL,
  template_id BIGINT NOT NULL,
  trigger_type VARCHAR(16) NOT NULL,
  status VARCHAR(16) NOT NULL DEFAULT 'pending',
  started_at DATETIME(6) NULL,
  finished_at DATETIME(6) NULL,
  total_rules INT NOT NULL DEFAULT 0,
  passed_rules INT NOT NULL DEFAULT 0,
  warning_rules INT NOT NULL DEFAULT 0,
  critical_rules INT NOT NULL DEFAULT 0,
  error_rules INT NOT NULL DEFAULT 0,
  risk_score INT NOT NULL DEFAULT 0,
  summary TEXT NULL,
  error_message TEXT NULL,
  requested_by_id BIGINT NULL,
  worker_id VARCHAR(100) NULL,
  heartbeat_at DATETIME(6) NULL,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (id),
  UNIQUE KEY uq_run_no (run_no),
  KEY ix_run_status (status),
  KEY ix_run_status_created (status, created_at),
  KEY ix_run_task_created (task_id, created_at),
  KEY ix_run_template (template_id),
  KEY ix_run_requested_by (requested_by_id),
  CONSTRAINT fk_run_task FOREIGN KEY (task_id) REFERENCES inspection_task (id) ON DELETE SET NULL,
  CONSTRAINT fk_run_template FOREIGN KEY (template_id) REFERENCES inspection_template (id) ON DELETE RESTRICT,
  CONSTRAINT fk_run_user FOREIGN KEY (requested_by_id) REFERENCES sys_user (id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS inspection_result (
  id BIGINT NOT NULL AUTO_INCREMENT,
  run_id BIGINT NOT NULL,
  rule_id BIGINT NULL,
  rule_name VARCHAR(160) NOT NULL,
  data_source VARCHAR(32) NOT NULL,
  status VARCHAR(16) NOT NULL,
  actual_value VARCHAR(255) NULL,
  expected_value VARCHAR(255) NULL,
  message TEXT NOT NULL,
  suggestion TEXT NULL,
  duration_ms INT NOT NULL DEFAULT 0,
  raw_data JSON NULL,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (id),
  KEY ix_result_run_status (run_id, status),
  KEY ix_result_rule (rule_id),
  CONSTRAINT fk_result_run FOREIGN KEY (run_id) REFERENCES inspection_run (id) ON DELETE CASCADE,
  CONSTRAINT fk_result_rule FOREIGN KEY (rule_id) REFERENCES inspection_rule (id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS inspection_issue (
  id BIGINT NOT NULL AUTO_INCREMENT,
  fingerprint VARCHAR(128) NOT NULL,
  rule_id BIGINT NULL,
  first_run_id BIGINT NULL,
  last_run_id BIGINT NULL,
  title VARCHAR(200) NOT NULL,
  description TEXT NOT NULL,
  severity VARCHAR(16) NOT NULL,
  status VARCHAR(16) NOT NULL DEFAULT 'open',
  occurrence_count INT NOT NULL DEFAULT 1,
  first_seen_at DATETIME(6) NOT NULL,
  last_seen_at DATETIME(6) NOT NULL,
  assigned_to_id BIGINT NULL,
  resolution TEXT NULL,
  resolved_at DATETIME(6) NULL,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (id),
  UNIQUE KEY uq_issue_fingerprint (fingerprint),
  KEY ix_issue_status_severity (status, severity),
  KEY ix_issue_last_seen (last_seen_at),
  KEY ix_issue_rule (rule_id),
  KEY ix_issue_first_run (first_run_id),
  KEY ix_issue_last_run (last_run_id),
  KEY ix_issue_assigned_to (assigned_to_id),
  CONSTRAINT fk_issue_rule FOREIGN KEY (rule_id) REFERENCES inspection_rule (id) ON DELETE SET NULL,
  CONSTRAINT fk_issue_first_run FOREIGN KEY (first_run_id) REFERENCES inspection_run (id) ON DELETE SET NULL,
  CONSTRAINT fk_issue_last_run FOREIGN KEY (last_run_id) REFERENCES inspection_run (id) ON DELETE SET NULL,
  CONSTRAINT fk_issue_user FOREIGN KEY (assigned_to_id) REFERENCES sys_user (id) ON DELETE SET NULL
) ENGINE=InnoDB;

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

CREATE TABLE IF NOT EXISTS notification_channel (
  id BIGINT NOT NULL AUTO_INCREMENT,
  name VARCHAR(100) NOT NULL,
  type VARCHAR(16) NOT NULL,
  webhook_ciphertext TEXT NOT NULL,
  secret_ciphertext TEXT NULL,
  dingtalk_keyword VARCHAR(100) NULL,
  enabled BOOLEAN NOT NULL DEFAULT TRUE,
  notify_on_warning BOOLEAN NOT NULL DEFAULT FALSE,
  notify_on_critical BOOLEAN NOT NULL DEFAULT TRUE,
  notify_on_failed BOOLEAN NOT NULL DEFAULT TRUE,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (id),
  UNIQUE KEY uq_notification_channel_name (name)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS notification_delivery (
  id BIGINT NOT NULL AUTO_INCREMENT,
  run_id BIGINT NOT NULL,
  channel_id BIGINT NOT NULL,
  event_type VARCHAR(32) NOT NULL,
  status VARCHAR(16) NOT NULL DEFAULT 'pending',
  attempt_count INT NOT NULL DEFAULT 0,
  next_retry_at DATETIME(6) NULL,
  last_error TEXT NULL,
  sent_at DATETIME(6) NULL,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (id),
  KEY ix_delivery_status_retry (status, next_retry_at),
  KEY ix_delivery_run (run_id),
  KEY ix_delivery_channel (channel_id),
  CONSTRAINT fk_delivery_run FOREIGN KEY (run_id) REFERENCES inspection_run (id) ON DELETE CASCADE,
  CONSTRAINT fk_delivery_channel FOREIGN KEY (channel_id) REFERENCES notification_channel (id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS alert_record (
  id BIGINT NOT NULL AUTO_INCREMENT,
  fingerprint VARCHAR(128) NOT NULL,
  alert_name VARCHAR(200) NOT NULL,
  severity VARCHAR(32) NOT NULL DEFAULT 'warning',
  priority VARCHAR(8) NOT NULL DEFAULT 'P2',
  category VARCHAR(64) NOT NULL DEFAULT '应用服务',
  alert_status VARCHAR(16) NOT NULL,
  screening_result VARCHAR(100) NOT NULL,
  screening_reason TEXT NOT NULL,
  summary TEXT NOT NULL,
  description TEXT NULL,
  labels JSON NOT NULL,
  annotations JSON NOT NULL,
  silenced_by JSON NOT NULL,
  inhibited_by JSON NOT NULL,
  receiver VARCHAR(200) NULL,
  generator_url TEXT NULL,
  starts_at DATETIME(6) NULL,
  ends_at DATETIME(6) NULL,
  first_seen_at DATETIME(6) NOT NULL,
  last_seen_at DATETIME(6) NOT NULL,
  resolved_at DATETIME(6) NULL,
  triage_status VARCHAR(16) NOT NULL DEFAULT 'untriaged',
  triage_note TEXT NULL,
  triaged_by_id BIGINT NULL,
  triaged_at DATETIME(6) NULL,
  raw_data JSON NOT NULL,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (id),
  UNIQUE KEY uq_alert_record_fingerprint (fingerprint),
  KEY ix_alert_lifecycle_priority (alert_status, priority),
  KEY ix_alert_triage_seen (triage_status, last_seen_at),
  KEY ix_alert_triaged_by (triaged_by_id),
  CONSTRAINT fk_alert_triaged_by FOREIGN KEY (triaged_by_id) REFERENCES sys_user (id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS inspection_report (
  id BIGINT NOT NULL AUTO_INCREMENT,
  report_no VARCHAR(40) NOT NULL,
  run_id BIGINT NOT NULL,
  run_no VARCHAR(40) NOT NULL,
  template_name VARCHAR(120) NOT NULL,
  title VARCHAR(240) NOT NULL,
  status VARCHAR(16) NOT NULL,
  risk_score INT NOT NULL,
  total_rules INT NOT NULL,
  passed_rules INT NOT NULL,
  warning_rules INT NOT NULL,
  critical_rules INT NOT NULL,
  error_rules INT NOT NULL,
  executive_summary TEXT NOT NULL,
  conclusion TEXT NOT NULL,
  findings JSON NOT NULL,
  recommendations JSON NOT NULL,
  generated_by VARCHAR(100) NOT NULL,
  generated_by_id BIGINT NULL,
  generated_at DATETIME(6) NOT NULL,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (id),
  UNIQUE KEY uq_inspection_report_no (report_no),
  UNIQUE KEY uq_inspection_report_run (run_id),
  KEY ix_report_generated (generated_at),
  KEY ix_report_status (status),
  KEY ix_report_generated_by (generated_by_id),
  CONSTRAINT fk_report_run FOREIGN KEY (run_id) REFERENCES inspection_run (id) ON DELETE CASCADE,
  CONSTRAINT fk_report_generated_by FOREIGN KEY (generated_by_id) REFERENCES sys_user (id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS audit_log (
  id BIGINT NOT NULL AUTO_INCREMENT,
  user_id BIGINT NULL,
  username VARCHAR(64) NULL,
  action VARCHAR(64) NOT NULL,
  resource_type VARCHAR(64) NOT NULL,
  resource_id VARCHAR(64) NULL,
  request_id VARCHAR(64) NULL,
  detail JSON NULL,
  ip_address VARCHAR(64) NULL,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (id),
  KEY ix_audit_created (created_at),
  KEY ix_audit_user (user_id),
  CONSTRAINT fk_audit_user FOREIGN KEY (user_id) REFERENCES sys_user (id) ON DELETE SET NULL
) ENGINE=InnoDB;

INSERT INTO inspection_template (
  code, name, description, tags, enabled, created_by_id
)
SELECT
  'platform-core',
  '核心平台综合巡检',
  '覆盖 Node 主机、Kubernetes Pod、数据中间件、服务可用性、严重告警和错误日志的综合基线巡检模板。',
  JSON_ARRAY('k8s', 'baseline', 'production'),
  TRUE,
  NULL
WHERE NOT EXISTS (SELECT 1 FROM inspection_template WHERE code = 'platform-core');

SET @template_id = (SELECT id FROM inspection_template WHERE code = 'platform-core' LIMIT 1);

INSERT INTO inspection_rule (
  template_id, name, category, data_source, query, comparison_operator,
  threshold, severity, weight, evaluation_window_seconds, aggregation,
  description, suggestion, enabled, sort_order
)
SELECT @template_id, '节点 CPU 使用率过高', 'Node 主机', 'prometheus',
  '100 - (avg by (instance) (rate(node_cpu_seconds_total{mode="idle"}[5m])) * 100)',
  'gt', 85, 'warning', 15, 300, 'max',
  '节点 CPU 使用率超过 85% 将持续影响业务响应。',
  '检查高 CPU 工作负载、扩缩容策略与节点负载分布。', TRUE, 10
WHERE NOT EXISTS (
  SELECT 1 FROM inspection_rule WHERE template_id = @template_id AND name = '节点 CPU 使用率过高'
);

INSERT INTO inspection_rule (
  template_id, name, category, data_source, query, comparison_operator,
  threshold, severity, weight, evaluation_window_seconds, aggregation,
  description, suggestion, enabled, sort_order
)
SELECT @template_id, '节点内存使用率过高', 'Node 主机', 'prometheus',
  '100 * (1 - node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes)',
  'gt', 90, 'critical', 25, 300, 'max',
  '节点可用内存不足可能触发 OOMKilled 和 Pod 漂移。',
  '检查内存泄漏、资源限制、节点内存压力与扩容需求。', TRUE, 20
WHERE NOT EXISTS (
  SELECT 1 FROM inspection_rule WHERE template_id = @template_id AND name = '节点内存使用率过高'
);

INSERT INTO inspection_rule (
  template_id, name, category, data_source, query, comparison_operator,
  threshold, severity, weight, evaluation_window_seconds, aggregation,
  description, suggestion, enabled, sort_order
)
SELECT @template_id, '存在 Down 的采集目标', '服务可用性', 'prometheus',
  'up == bool 0', 'gt', 0, 'critical', 30, 300, 'max',
  'Prometheus 采集目标不可用会导致观测盲区。',
  '检查目标端口、ServiceMonitor、网络策略和 Pod 状态。', TRUE, 30
WHERE NOT EXISTS (
  SELECT 1 FROM inspection_rule WHERE template_id = @template_id AND name = '存在 Down 的采集目标'
);

INSERT INTO inspection_rule (
  template_id, name, category, data_source, query, comparison_operator,
  threshold, severity, weight, evaluation_window_seconds, aggregation,
  description, suggestion, enabled, sort_order
)
SELECT @template_id, '严重告警未恢复', '业务告警', 'alertmanager',
  '{"labels":{"severity":"critical"}}', 'gt', 0, 'critical', 30, 300, 'max',
  'Alertmanager 中存在未静默、未抑制的严重告警。',
  '结合告警详情、日志和链路数据定位根因，并完成告警闭环。', TRUE, 40
WHERE NOT EXISTS (
  SELECT 1 FROM inspection_rule WHERE template_id = @template_id AND name = '严重告警未恢复'
);

INSERT INTO inspection_rule (
  template_id, name, category, data_source, query, comparison_operator,
  threshold, severity, weight, evaluation_window_seconds, aggregation,
  description, suggestion, enabled, sort_order
)
SELECT @template_id, '应用错误日志突增', '应用日志', 'elasticsearch',
  '{"index":"logs-*","query":{"bool":{"filter":[{"term":{"log.level":"ERROR"}},{"range":{"@timestamp":{"gte":"now-5m"}}}]}}}',
  'gt', 20, 'warning', 20, 300, 'max',
  '最近 5 分钟错误日志数量超过基线，可能存在应用异常。',
  '按服务聚合错误码和异常堆栈，关联最近发布与依赖故障。', TRUE, 50
WHERE NOT EXISTS (
  SELECT 1 FROM inspection_rule WHERE template_id = @template_id AND name = '应用错误日志突增'
);

INSERT INTO inspection_rule (
  template_id, name, category, data_source, query, comparison_operator,
  threshold, severity, weight, evaluation_window_seconds, aggregation,
  description, suggestion, enabled, sort_order
)
SELECT
  @template_id, r.name, r.category, r.data_source, r.query, r.comparison_operator,
  r.threshold, r.severity, r.weight, 300, r.aggregation,
  r.description, r.suggestion, TRUE, r.sort_order
FROM (
  SELECT
    '节点磁盘使用率过高' AS name, 'Node 主机' AS category,
    'prometheus' AS data_source,
    '100 * (1 - node_filesystem_avail_bytes{mountpoint="/",fstype!~"tmpfs|overlay"} / node_filesystem_size_bytes{mountpoint="/",fstype!~"tmpfs|overlay"})' AS query,
    'gt' AS comparison_operator, CAST(90 AS DECIMAL(18,4)) AS threshold,
    'critical' AS severity, 25 AS weight, 'max' AS aggregation,
    '节点根文件系统可用空间低于 10%，可能导致写入失败或服务不可用。' AS description,
    '检查磁盘占用目录、容器日志、镜像缓存和卷使用量，清理或扩容节点磁盘。' AS suggestion,
    60 AS sort_order
  UNION ALL
  SELECT
    '节点 inode 使用率过高', 'Node 主机', 'prometheus',
    '100 * (1 - node_filesystem_files_free{mountpoint="/",fstype!~"tmpfs|overlay"} / node_filesystem_files{mountpoint="/",fstype!~"tmpfs|overlay"})',
    'gt', 85, 'warning', 15, 'max',
    '节点文件系统 inode 接近耗尽时会阻止创建新文件。',
    '查找大量小文件和已删除但仍被进程占用的文件，清理或迁移数据。',
    70
  UNION ALL
  SELECT
    'Kubernetes Pod 未就绪', 'Kubernetes Pod', 'prometheus',
    '(kube_pod_status_ready{condition="true"} == bool 0) and on(namespace,pod) (kube_pod_status_phase{phase!~"Succeeded|Failed"} == 1)',
    'gt', 0, 'critical', 30, 'max',
    '存在尚未进入 Ready 状态的运行中 Pod。',
    '查看 Pod 描述、容器状态、事件、探针和调度约束，确认无法就绪的原因。',
    100
  UNION ALL
  SELECT
    'Kubernetes Pod 处于 Failed 或 Unknown', 'Kubernetes Pod', 'prometheus',
    'kube_pod_status_phase{phase=~"Failed|Unknown"} == 1',
    'gt', 0, 'critical', 30, 'max',
    '存在 Failed 或 Unknown 状态的 Pod，可能已经无法运行或失去状态上报。',
    '结合 Pod 事件、容器退出码和节点状态定位原因，并确认控制器是否完成重建。',
    110
  UNION ALL
  SELECT
    'Kubernetes 容器频繁重启', 'Kubernetes Pod', 'prometheus',
    'increase(kube_pod_container_status_restarts_total[15m])',
    'gt', 3, 'warning', 20, 'max',
    '容器在 15 分钟内重启超过 3 次，可能影响服务稳定性。',
    '检查终止原因、OOMKilled、启动探针、依赖连接和最近配置变更。',
    120
  UNION ALL
  SELECT
    'MySQL 实例不可用', '数据中间件', 'prometheus', 'mysql_up == bool 0',
    'gt', 0, 'critical', 30, 'max',
    'MySQL Exporter 报告一个或多个 MySQL 实例不可采集。',
    '检查 MySQL 实例进程、连接数、账号权限、网络和 Exporter 日志。',
    300
  UNION ALL
  SELECT
    'Redis 实例不可用', '数据中间件', 'prometheus', 'redis_up == bool 0',
    'gt', 0, 'critical', 30, 'max',
    'Redis Exporter 报告一个或多个 Redis 实例不可用。',
    '检查 Redis 主从状态、内存上限、认证配置、网络和 Exporter 日志。',
    310
  UNION ALL
  SELECT
    'Kafka Broker 数量异常', '数据中间件', 'prometheus', 'kafka_brokers',
    'lt', 1, 'critical', 35, 'max',
    'Kafka Exporter 未发现可用 Broker，集群可能不可用。',
    '检查 Broker 进程、集群注册状态、网络连通性和 Kafka Exporter 配置。',
    320
  UNION ALL
  SELECT
    'Kafka 分区副本不足', '数据中间件', 'prometheus',
    'kafka_topic_partition_under_replicated_partition',
    'gt', 0, 'critical', 25, 'max',
    'Kafka 存在副本数不足的分区，数据可用性和写入可靠性下降。',
    '检查离线 Broker、ISR 收缩原因、Controller 状态和副本恢复进度。',
    330
) AS r
LEFT JOIN inspection_rule AS existing
  ON existing.template_id = @template_id AND existing.name = r.name
WHERE existing.id IS NULL;

INSERT INTO inspection_task (
  name, description, template_id, cron_expression, schedule_enabled, timezone,
  next_run_at, enabled, created_by_id
)
SELECT
  '核心平台每 6 小时巡检',
  '默认巡检计划，可按维护窗口调整。',
  @template_id,
  '0 */6 * * *',
  TRUE,
  'Asia/Shanghai',
  DATE_ADD(UTC_TIMESTAMP(6), INTERVAL 6 HOUR),
  TRUE,
  NULL
WHERE NOT EXISTS (
  SELECT 1 FROM inspection_task WHERE name = '核心平台每 6 小时巡检'
);
