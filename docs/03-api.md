# 智巡平台接口文档

## 1. 基础约定

- Base URL：`/api/v1`
- 内容类型：`application/json`
- 认证：`Authorization: Bearer <JWT>`
- 时间：API 输出 UTC 时间，前端转换为本地时区。
- 分页：`page` 从 1 开始，`page_size` 默认 20，最大 100。
- 请求链路：客户端可传 `X-Request-ID`，服务端无值时会自动生成并在响应头返回。
- 在线 OpenAPI：`GET /docs`、`GET /redoc`、`GET /openapi.json`。

### 1.1 认证示例

```http
POST /api/v1/auth/login
Content-Type: application/json

{
  "username": "admin",
  "password": "<configured-password>"
}
```

```json
{
  "access_token": "<JWT>",
  "token_type": "bearer",
  "expires_in": 28800,
  "user": {
    "id": 1,
    "username": "admin",
    "display_name": "系统管理员",
    "role": "admin",
    "is_active": true
  }
}
```

### 1.2 错误格式

业务错误由 FastAPI 返回：

```json
{
  "detail": "当前用户无权执行该操作"
}
```

请求参数校验错误时 `detail` 为数组。未处理异常返回：

```json
{
  "detail": "服务内部错误",
  "request_id": "..."
}
```

| 状态码 | 含义 |
| --- | --- |
| 200 | 查询或更新成功 |
| 201 | 资源创建成功 |
| 202 | 巡检或重试已进入队列 |
| 400 | 业务规则拒绝 |
| 401 | 未登录或 JWT 失效 |
| 403 | 角色权限不足 |
| 404 | 资源不存在 |
| 409 | 状态冲突或唯一约束冲突 |
| 422 | 参数、Cron、查询格式校验失败 |
| 502 | 通知渠道测试失败 |
| 503 | 数据库未就绪 |

## 2. 权限矩阵

| 接口组 | viewer | operator | admin |
| --- | --- | --- | --- |
| 总览、模板、任务、记录、问题查询 | 是 | 是 | 是 |
| 创建/修改模板、规则、任务 | 否 | 是 | 是 |
| 发起/重试巡检 | 否 | 是 | 是 |
| 处理风险问题 | 否 | 是 | 是 |
| 查看通知渠道 | 否 | 是 | 是 |
| 新建/修改/测试通知渠道 | 否 | 否 | 是 |
| 用户管理与审计 | 否 | 否 | 是 |

## 3. 健康检查

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/health/live` | 进程存活 |
| GET | `/health/ready` | 数据库可连接 |

## 4. 认证与用户

| 方法 | 路径 | 权限 | 说明 |
| --- | --- | --- | --- |
| POST | `/auth/login` | 公开 | 登录 |
| GET | `/auth/me` | 登录 | 当前用户 |
| GET | `/users` | admin | 用户列表 |
| POST | `/users` | admin | 创建用户 |
| PATCH | `/users/{user_id}` | admin | 更新用户 |

创建用户：

```json
{
  "username": "deane",
  "password": "A-Strong-Password-123",
  "display_name": "Deane",
  "role": "operator",
  "is_active": true
}
```

更新用户字段均可选：`display_name`、`password`、`role`、`is_active`。

## 5. 运行总览

### GET `/dashboard`

返回整体状态、风险评分、集成最近测试快照、问题统计、最近运行、7 日趋势和组件状态。该接口不访问外部观测系统；`integration_status.tested_at` 表示快照时间。

```json
{
  "overall_status": "warning",
  "risk_score": 37,
  "active_issues": 4,
  "critical_issues": 1,
  "today_runs": 12,
  "failed_runs_24h": 1,
  "schedule_enabled": 6,
  "integration_status": [
    {
      "name": "Prometheus",
      "configured": true,
      "reachable": true,
      "latency_ms": 18,
      "message": "连接正常"
    }
  ],
  "recent_runs": [],
  "top_issues": [],
  "run_trend": [],
  "components": []
}
```

## 6. 巡检模板与规则

| 方法 | 路径 | 权限 | 说明 |
| --- | --- | --- | --- |
| GET | `/templates` | 登录 | 分页查询模板 |
| GET | `/templates/{template_id}` | 登录 | 模板与规则详情 |
| POST | `/templates` | operator+ | 创建模板 |
| PATCH | `/templates/{template_id}` | operator+ | 修改模板元数据 |
| POST | `/templates/{template_id}/rules` | operator+ | 添加规则 |
| PATCH | `/templates/rules/{rule_id}` | operator+ | 修改规则 |
| DELETE | `/templates/rules/{rule_id}` | operator+ | 停用规则 |

模板查询参数：`page`、`page_size`、`keyword`、`enabled`。

创建模板：

```json
{
  "code": "spring-service-core",
  "name": "Spring Boot 服务基线",
  "description": "检查服务可用性和错误日志",
  "tags": ["spring-boot", "production"],
  "enabled": true,
  "rules": []
}
```

添加 Prometheus 规则：

```json
{
  "name": "服务实例不可用",
  "category": "服务可用性",
  "data_source": "prometheus",
  "query": "sum(up{job=\"spring-services\"} == 0)",
  "comparison_operator": "gt",
  "threshold": 0,
  "severity": "critical",
  "weight": 30,
  "evaluation_window_seconds": 300,
  "aggregation": "max",
  "description": "存在不可采集或不可用的服务实例",
  "suggestion": "检查 Pod、Service 与 ServiceMonitor",
  "enabled": true,
  "sort_order": 10
}
```

添加 Alertmanager 规则：

```json
{
  "name": "严重告警未恢复",
  "category": "业务告警",
  "data_source": "alertmanager",
  "query": "{\"labels\":{\"severity\":\"critical\"}}",
  "comparison_operator": "gt",
  "threshold": 0,
  "severity": "critical",
  "weight": 30,
  "evaluation_window_seconds": 300,
  "aggregation": "max",
  "enabled": true,
  "sort_order": 20
}
```

添加 Elasticsearch 规则：

```json
{
  "name": "错误日志突增",
  "category": "应用日志",
  "data_source": "elasticsearch",
  "query": "{\"index\":\"logs-*\",\"query\":{\"bool\":{\"filter\":[{\"term\":{\"log.level\":\"ERROR\"}},{\"range\":{\"@timestamp\":{\"gte\":\"now-5m\"}}}]}}}",
  "comparison_operator": "gt",
  "threshold": 50,
  "severity": "warning",
  "weight": 20,
  "evaluation_window_seconds": 300,
  "aggregation": "max",
  "enabled": true,
  "sort_order": 30
}
```

字段语义：

| 字段 | 说明 |
| --- | --- |
| `comparison_operator` | `gt/gte/lt/lte/eq/ne` |
| `threshold` | 判定阈值 |
| `severity` | `info/warning/critical` |
| `weight` | 风险评分权重，1 到 100 |
| `aggregation` | `max/min/avg/sum/count` |
| `evaluation_window_seconds` | 规则时间窗口，30 到 86400 秒 |

单个模板最多 200 条规则，查询表达式最长 10000 字符。

## 7. 巡检任务

| 方法 | 路径 | 权限 | 说明 |
| --- | --- | --- | --- |
| GET | `/tasks` | 登录 | 任务列表 |
| GET | `/tasks/{task_id}` | 登录 | 任务详情 |
| POST | `/tasks` | operator+ | 新建任务 |
| PATCH | `/tasks/{task_id}` | operator+ | 修改任务 |
| POST | `/tasks/{task_id}/run` | operator+ | 立即执行任务 |

创建任务：

```json
{
  "name": "Spring Boot 服务每 2 小时巡检",
  "description": "生产环境服务可用性检查",
  "template_id": 2,
  "cron_expression": "0 */2 * * *",
  "schedule_enabled": true,
  "timezone": "Asia/Shanghai",
  "enabled": true
}
```

启用定时时必须提供合法五段 Cron。立即执行任务返回 `202` 和待执行运行记录。

## 8. 巡检运行

| 方法 | 路径 | 权限 | 说明 |
| --- | --- | --- | --- |
| GET | `/runs` | 登录 | 运行历史 |
| GET | `/runs/{run_id}` | 登录 | 运行详情与规则结果 |
| POST | `/runs` | operator+ | 按模板发起巡检 |
| POST | `/runs/{run_id}/retry` | operator+ | 重试失败或部分完成运行 |

运行查询参数：`page`、`page_size`、`status`、`template_id`、`task_id`、`started_after`、`started_before`。

按模板发起：

```json
{
  "template_id": 1,
  "task_id": null
}
```

运行状态：`pending/running/success/warning/critical/partial/failed`。

结果状态：`pass/warning/critical/error/skipped`。

每条规则结果除聚合 `actual_value` 外，还返回 `resource_values`：

```json
{
  "actual_value": "91.5",
  "resource_values": [
    {
      "name": "node-a / node",
      "labels": {
        "instance": "node-a",
        "job": "node"
      },
      "actual_value": "91.5",
      "triggered": true
    }
  ]
}
```

- Prometheus 保存向量结果的标签和每个样本实际值，最多返回 50 条。
- `triggered` 表示该资源样本本身是否越过规则阈值；触发资源排在列表前面，聚合实际值仍保存在结果主字段中。
- Alertmanager 返回匹配告警的标签，每条活跃告警实际值为 `1`。
- Elasticsearch 最多返回 20 条资源的服务、Pod、主机、索引和时间等安全字段，不保存日志正文。
- PromQL 需要通过 `by (instance)`、`by (pod, service)` 等方式保留资源标签，才能在结果中展示对应资源。

## 9. 风险问题

| 方法 | 路径 | 权限 | 说明 |
| --- | --- | --- | --- |
| GET | `/issues` | 登录 | 问题列表 |
| GET | `/issues/{issue_id}` | 登录 | 问题详情 |
| PATCH | `/issues/{issue_id}` | operator+ | 认领或关闭问题 |

列表参数：`page`、`page_size`、`status`、`severity`、`keyword`。

认领：

```json
{
  "status": "acknowledged",
  "resolution": null
}
```

关闭：

```json
{
  "status": "resolved",
  "resolution": "扩容节点内存并验证连续两次巡检通过"
}
```

## 10. 告警初筛与巡检报告

### 10.1 告警初筛

| 方法 | 路径 | 权限 | 说明 |
| --- | --- | --- | --- |
| GET | `/alerts` | 登录 | 查询告警快照与初筛统计 |
| POST | `/alerts/sync` | operator+ | 从 Alertmanager 同步当前告警 |
| PATCH | `/alerts/{alert_id}` | operator+ | 确认、忽略或重置初筛结论 |

同步操作会读取 Alertmanager `/api/v2/alerts`，包含活跃、被静默和被抑制的告警。每条告警保存标签、注解、优先级、自动分类、初筛原因和人工结论。再次同步会保留人工确认或忽略结果，并将不再存在的告警标记为 `resolved`。

初筛更新请求：

```json
{
  "triage_status": "confirmed",
  "note": "已确认影响订单查询，正在处理"
}
```

`triage_status` 可选值：`untriaged`、`confirmed`、`ignored`。

### 10.2 巡检报告

| 方法 | 路径 | 权限 | 说明 |
| --- | --- | --- | --- |
| GET | `/reports` | 登录 | 分页查询报告 |
| POST | `/reports` | operator+ | 从已完成巡检生成或刷新报告 |
| GET | `/reports/{report_id}` | 登录 | 报告详情 |

生成请求：

```json
{
  "run_id": 123
}
```

报告是生成时刻的快照，包含执行摘要、结论、规则统计、风险评分、异常规则、资源明细和整改建议。同一 `run_id` 重复生成会刷新同一报告。

## 11. 系统管理与通知

| 方法 | 路径 | 权限 | 说明 |
| --- | --- | --- | --- |
| GET | `/integrations/status` | 登录 | 三个观测源实时健康检查 |
| GET | `/integrations/configs` | operator+ | 查询三个数据源配置，不返回凭据明文 |
| PUT | `/integrations/configs/{source}` | admin | 保存数据源配置 |
| POST | `/integrations/configs/{source}/test` | operator+ | 使用已保存配置测试连通性 |
| GET | `/integrations/channels` | operator+ | 通知渠道列表 |
| POST | `/integrations/channels` | admin | 新建渠道 |
| PATCH | `/integrations/channels/{id}` | admin | 修改渠道 |
| DELETE | `/integrations/channels/{id}` | admin | 停用渠道 |
| POST | `/integrations/channels/{id}/test` | admin | 发送测试消息 |
| GET | `/integrations/deliveries` | admin | 通知投递记录 |

`source` 可选值：`prometheus`、`alertmanager`、`elasticsearch`。

保存 Prometheus 配置：

```json
{
  "base_url": "http://prometheus.monitoring.svc:9090",
  "enabled": true,
  "auth_type": "bearer",
  "username": null,
  "credential": "<token>",
  "verify_tls": true,
  "timeout_seconds": 8
}
```

认证方式：

| 数据源 | 支持的 `auth_type` |
| --- | --- |
| Prometheus | `none`、`bearer` |
| Alertmanager | `none`、`bearer` |
| Elasticsearch | `none`、`basic`、`api_key` |

`credential` 只在首次填写或明确更换时提交。已有凭据且不更换时省略该字段。响应只包含 `credential_configured`，不会返回 Token、密码或 API Key。

连通性测试响应：

```json
{
  "source": "prometheus",
  "reachable": true,
  "latency_ms": 18,
  "message": "连接正常",
  "tested_at": "2026-12-15T02:30:00"
}
```

新建渠道：

```json
{
  "name": "生产运维值班群",
  "type": "wecom",
  "webhook_url": "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=...",
  "secret": null,
  "dingtalk_keyword": null,
  "enabled": true,
  "notify_on_warning": false,
  "notify_on_critical": true,
  "notify_on_failed": true
}
```

`webhook_url` 和 `secret` 不会出现在查询响应中。

钉钉机器人启用“自定义关键词”安全校验时必须配置相同的 `dingtalk_keyword`：

```json
{
  "name": "生产运维钉钉群",
  "type": "dingtalk",
  "webhook_url": "https://oapi.dingtalk.com/robot/send?access_token=...",
  "secret": "SEC...",
  "dingtalk_keyword": "运维巡检",
  "enabled": true
}
```

系统发送测试消息和巡检通知时会自动把关键词加入消息标题与正文。`secret` 加密保存且永不返回；`dingtalk_keyword` 会返回给页面供编辑查看。

## 12. 审计

### GET `/audits`

管理员权限。参数：`page`、`page_size`、`action`、`resource_type`。

审计记录包含操作人、动作、资源、请求 ID、IP、详情和创建时间。

## 13. 数据源查询约定

### Prometheus

直接传递 PromQL。建议在 PromQL 中显式使用 `rate`、`increase` 或 `avg_over_time` 等时间窗口函数。

### Alertmanager

```json
{
  "labels": {
    "severity": "critical",
    "service": "order-api"
  }
}
```

所有标签为精确匹配。不传 `labels` 时统计所有 active 告警。

### Elasticsearch

```json
{
  "index": "logs-spring-*",
  "query": {
    "bool": {
      "filter": [
        {"term": {"log.level": "ERROR"}},
        {"range": {"@timestamp": {"gte": "now-10m"}}}
      ]
    }
  }
}
```

查询只读取命中总数，不返回日志正文。

