export type UserRole = 'admin' | 'operator' | 'viewer'
export type RunStatus = 'pending' | 'running' | 'success' | 'warning' | 'critical' | 'partial' | 'failed'
export type ResultStatus = 'pass' | 'warning' | 'critical' | 'error' | 'skipped'
export type Severity = 'info' | 'warning' | 'critical'
export type IssueStatus = 'open' | 'acknowledged' | 'resolved' | 'ignored'
export type DataSource = 'prometheus' | 'alertmanager' | 'elasticsearch'
export type IntegrationAuthType = 'none' | 'bearer' | 'basic' | 'api_key'
export type ComparisonOperator = 'gt' | 'gte' | 'lt' | 'lte' | 'eq' | 'ne'
export type AlertLifecycleStatus = 'firing' | 'pending' | 'suppressed' | 'resolved'
export type AlertTriageStatus = 'untriaged' | 'confirmed' | 'ignored'

export interface User {
  id: number
  username: string
  display_name: string
  role: UserRole
  is_active: boolean
  last_login_at: string | null
  created_at: string
}

export interface LoginResponse {
  access_token: string
  token_type: string
  expires_in: number
  user: User
}

export interface Page<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

export interface TemplateBrief {
  id: number
  code: string
  name: string
}

export interface Rule {
  id: number
  template_id: number
  name: string
  category: string
  data_source: DataSource
  query: string
  comparison_operator: ComparisonOperator
  threshold: string
  severity: Severity
  weight: number
  evaluation_window_seconds: number
  aggregation: string
  description: string | null
  suggestion: string | null
  enabled: boolean
  sort_order: number
  created_at: string
  updated_at: string
}

export interface InspectionTemplate {
  id: number
  code: string
  name: string
  description: string | null
  tags: string[]
  enabled: boolean
  created_by_id: number | null
  rules: Rule[]
  created_at: string
  updated_at: string
}

export interface InspectionTask {
  id: number
  name: string
  description: string | null
  template_id: number
  template: TemplateBrief
  cron_expression: string | null
  schedule_enabled: boolean
  timezone: string
  next_run_at: string | null
  last_run_at: string | null
  enabled: boolean
  created_at: string
  updated_at: string
}

export interface InspectionRun {
  id: number
  run_no: string
  task_id: number | null
  template_id: number
  template: TemplateBrief
  trigger_type: 'manual' | 'scheduled' | 'retry'
  status: RunStatus
  started_at: string | null
  finished_at: string | null
  total_rules: number
  passed_rules: number
  warning_rules: number
  critical_rules: number
  error_rules: number
  risk_score: number
  summary: string | null
  error_message: string | null
  created_at: string
}

export interface InspectionResult {
  id: number
  rule_id: number | null
  rule_name: string
  data_source: DataSource
  status: ResultStatus
  actual_value: string | null
  expected_value: string | null
  message: string
  suggestion: string | null
  duration_ms: number
  raw_data: Record<string, unknown> | null
  resource_values: Array<{
    name: string
    labels: Record<string, string>
    actual_value: string
    triggered: boolean
  }>
}

export interface RunDetail extends InspectionRun {
  results: InspectionResult[]
}

export interface Issue {
  id: number
  title: string
  description: string
  severity: Severity
  status: IssueStatus
  rule_id: number | null
  first_run_id: number | null
  last_run_id: number | null
  occurrence_count: number
  first_seen_at: string
  last_seen_at: string
  assigned_to_id: number | null
  resolution: string | null
  resolved_at: string | null
}

export interface IntegrationStatus {
  source: DataSource
  name: string
  enabled: boolean
  configured: boolean
  reachable: boolean
  latency_ms: number | null
  message: string
  tested_at: string | null
}

export interface IntegrationConfig {
  id: number
  source: DataSource
  name: string
  base_url: string
  enabled: boolean
  auth_type: IntegrationAuthType
  username: string | null
  credential_configured: boolean
  verify_tls: boolean
  timeout_seconds: number
  last_test_at: string | null
  last_test_ok: boolean | null
  last_test_latency_ms: number | null
  last_test_message: string | null
  updated_by_id: number | null
  created_at: string
  updated_at: string
}

export interface IntegrationTestResult {
  source: DataSource
  reachable: boolean
  latency_ms: number
  message: string
  tested_at: string
}

export interface Dashboard {
  generated_at: string
  overall_status: 'healthy' | 'warning' | 'critical'
  risk_score: number
  active_issues: number
  critical_issues: number
  today_runs: number
  failed_runs_24h: number
  schedule_enabled: number
  integration_status: IntegrationStatus[]
  issue_severity: Array<{ key: string; count: number }>
  recent_runs: InspectionRun[]
  top_issues: Issue[]
  run_trend: Array<{ date: string; success: number; warning: number; critical: number; failed: number }>
  components: Array<{
    name: string
    scope: string
    status: string
    active_alerts: number
    critical_rule_count: number
  }>
}

export interface NotificationChannel {
  id: number
  name: string
  type: 'wecom' | 'dingtalk'
  dingtalk_keyword: string | null
  enabled: boolean
  notify_on_warning: boolean
  notify_on_critical: boolean
  notify_on_failed: boolean
  created_at: string
  updated_at: string
}

export interface AuditLog {
  id: number
  username: string | null
  action: string
  resource_type: string
  resource_id: string | null
  request_id: string | null
  detail: Record<string, unknown> | null
  ip_address: string | null
  created_at: string
}

export interface AlertRecord {
  id: number
  fingerprint: string
  alert_name: string
  severity: string
  priority: string
  category: string
  alert_status: AlertLifecycleStatus
  screening_result: string
  screening_reason: string
  summary: string
  description: string | null
  labels: Record<string, string>
  annotations: Record<string, string>
  silenced_by: string[]
  inhibited_by: string[]
  receiver: string | null
  generator_url: string | null
  starts_at: string | null
  ends_at: string | null
  first_seen_at: string
  last_seen_at: string
  resolved_at: string | null
  triage_status: AlertTriageStatus
  triage_note: string | null
  triaged_by_id: number | null
  triaged_at: string | null
}

export interface AlertPage {
  items: AlertRecord[]
  total: number
  page: number
  page_size: number
  summary: {
    active_total: number
    p1_count: number
    p2_count: number
    untriaged_count: number
    suppressed_count: number
    confirmed_count: number
    ignored_count: number
    last_synced_at: string | null
  }
}

export interface AlertSyncResult {
  fetched: number
  created: number
  updated: number
  resolved: number
  synced_at: string
}

export interface ReportFinding {
  rule_id: number | null
  rule_name: string
  status: string
  category: string | null
  actual_value: string | null
  expected_value: string | null
  message: string
  suggestion: string | null
  resources: Array<{
    name: string
    labels: Record<string, string>
    actual_value: string
    triggered?: boolean
  }>
}

export interface InspectionReport {
  id: number
  report_no: string
  run_id: number
  run_no: string
  template_name: string
  title: string
  status: RunStatus
  risk_score: number
  total_rules: number
  passed_rules: number
  warning_rules: number
  critical_rules: number
  error_rules: number
  executive_summary: string
  conclusion: string
  findings: ReportFinding[]
  recommendations: string[]
  generated_by: string
  generated_by_id: number | null
  generated_at: string
  created_at: string
  updated_at: string
}

