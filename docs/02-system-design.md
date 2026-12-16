# 智巡平台系统设计

## 1. 设计目标

系统以“控制面与执行面分离”为核心原则：API 负责认证、配置和查询；Scheduler 负责生成计划运行；Worker 负责调用外部观测系统并保存结果。任务通过 MySQL 作为持久化队列和唯一状态源，V1.0 不强制引入 Redis、Kafka 等额外基础设施。

设计重点包括：

- 外部观测系统故障隔离。
- 多副本调度和执行的一致性。
- 长任务与 Web 请求隔离。
- 历史结果和问题追踪的数据完整性。
- 生产配置、密钥和操作审计安全。

## 2. 总体架构

```mermaid
flowchart LR
    U[运维用户] --> N[Nginx / Ingress]
    N --> W[Vue 3 Web]
    N --> A[FastAPI API]
    A --> DB[(MySQL 8)]
    S[Scheduler] --> DB
    K[Worker] --> DB
    K --> DB
    K --> P[Prometheus]
    K --> AM[Alertmanager]
    K --> ES[Elasticsearch]
    K --> C[企业微信 / 钉钉]
    A --> P
    A --> AM
    A --> ES
```

### 2.1 进程职责

| 进程 | 入口 | 职责 | 横向扩展 |
| --- | --- | --- | --- |
| API | `app.main:app` | 登录、RBAC、配置、查询、集成健康检查 | 支持多副本 |
| Scheduler | `python -m app.scheduler` | 扫描到期任务、行锁领取、生成运行记录 | 支持多副本，数据库锁防重 |
| Worker | `python -m app.worker` | 领取运行、执行规则、归并问题、处理通知 | 支持多副本 |
| Web | Nginx + Vue 静态资源 | 控制台与 API 反向代理 | 支持多副本 |

开发环境可通过 `EMBEDDED_SCHEDULER` 和 `EMBEDDED_WORKER` 在 API 进程内启动后台循环；生产环境必须设为 `false`。

## 3. 技术选型

| 层 | 选型 | 选择原因 |
| --- | --- | --- |
| 后端 | FastAPI + Pydantic | 类型清晰、OpenAPI 原生、异步生态成熟 |
| ORM | SQLAlchemy 2 Async | 事务、锁和异步数据库访问统一 |
| 数据库 | MySQL 8 | 团队易维护；行锁 `FOR UPDATE SKIP LOCKED` 支持数据库队列 |
| 调度 | Croniter + 数据库扫描 | 不引入额外组件，计划状态可审计和恢复 |
| 前端 | Vue 3 + TypeScript + Vite | 组件化、类型安全、构建简单 |
| 通知 | 企业微信/钉钉 Webhook | 复用现有值班渠道 |
| 部署 | Docker Compose / Kubernetes | 本地快速联调与生产容器编排兼顾 |

## 4. 后端分层

```text
app/
├─ api/          # 路由、鉴权依赖、HTTP 契约
├─ core/         # 配置、JWT、密码哈希
├─ db/           # 引擎、会话、基础模型
├─ models/       # SQLAlchemy 实体
├─ schemas/      # Pydantic 输入输出契约
├─ services/     # 连接器、执行引擎、调度、通知、审计
├─ main.py       # API 生命周期与中间件
├─ scheduler.py  # 独立调度进程入口
└─ worker.py     # 独立执行进程入口
```

路由不直接执行外部观测查询。规则执行统一进入 `inspection_engine`，避免在 API 和调度器间产生两套行为。

## 5. 数据模型

```mermaid
erDiagram
    SYS_USER ||--o{ INSPECTION_TEMPLATE : creates
    INSPECTION_TEMPLATE ||--o{ INSPECTION_RULE : contains
    INSPECTION_TEMPLATE ||--o{ INSPECTION_TASK : used_by
    INSPECTION_TASK ||--o{ INSPECTION_RUN : generates
    INSPECTION_TEMPLATE ||--o{ INSPECTION_RUN : executes
    INSPECTION_RUN ||--o{ INSPECTION_RESULT : has
    INSPECTION_RULE ||--o{ INSPECTION_RESULT : snapshots
    INSPECTION_RULE ||--o{ INSPECTION_ISSUE : aggregates
    INSPECTION_RUN ||--o{ NOTIFICATION_DELIVERY : notifies
    NOTIFICATION_CHANNEL ||--o{ NOTIFICATION_DELIVERY : sends
    SYS_USER ||--o{ AUDIT_LOG : performs
```

### 5.1 关键表

| 表 | 用途 | 关键约束 |
| --- | --- | --- |
| `sys_user` | 用户与角色 | 用户名唯一，Argon2 密码 |
| `inspection_template` | 可复用巡检模板 | 模板编码唯一 |
| `inspection_rule` | 单条检查规则 | 关联模板，规则可停用 |
| `inspection_task` | 手动/定时任务 | `next_run_at` 索引 |
| `inspection_run` | 一次执行快照 | 运行编号唯一，状态/时间索引 |
| `inspection_result` | 逐规则结果 | 关联运行和原规则 |
| `inspection_issue` | 跨运行问题归并 | 指纹唯一 |
| `integration_config` | 观测源地址、认证、超时与最近测试状态 | 数据源唯一，凭据密文保存 |
| `notification_channel` | 通知渠道 | Webhook 加密 |
| `notification_delivery` | 通知投递记录 | 状态与重试时间索引 |
| `audit_log` | 操作审计 | 请求 ID、用户、资源、IP |

### 5.2 事务边界

- API 创建运行、更新任务时间和审计日志在同一事务提交。
- Scheduler 为每个到期任务单独提交，避免单个异常回滚全部计划。
- Worker 先提交 `running` 和租约，再执行网络查询，最后提交结果、问题、通知队列和运行状态。
- 问题归并使用数据库唯一指纹 + savepoint 处理并发首次发现。

## 6. 关键流程

### 6.1 手动巡检

```mermaid
sequenceDiagram
    participant U as 用户
    participant A as API
    participant D as MySQL
    participant K as Worker
    participant O as 观测系统
    U->>A: POST /runs
    A->>D: 创建 pending run + audit
    A-->>U: 202 run
    loop 轮询
        K->>D: 行锁领取 pending/过期 running
        D-->>K: run
    end
    K->>O: 并行查询规则
    O-->>K: 指标/告警/日志数量
    K->>D: results + issues + run status
    U->>A: GET /runs/{id}
    A-->>U: 执行详情
```

### 6.2 定时巡检

```mermaid
sequenceDiagram
    participant S as Scheduler
    participant D as MySQL
    participant K as Worker
    S->>D: 查询 next_run_at <= now
    S->>D: SELECT ... FOR UPDATE SKIP LOCKED
    S->>D: 创建 scheduled run
    S->>D: 更新 last/next_run_at
    K->>D: 领取 scheduled run
```

多副本调度器可能同时读取候选任务，但行锁和提交后的二次条件检查保证同一到期周期只生成一条运行。

### 6.3 通知投递

Worker 完成运行后，根据严重级别查询启用渠道并创建 `notification_delivery`。投递器逐个读取到期记录，解密 Webhook，调用企业微信或钉钉；失败记录错误和下次重试时间，采用 1、2、4、8、16 分钟指数退避，最多 5 次。

## 7. 规则执行引擎

### 7.1 输入

执行器加载运行关联的模板、启用规则和已启用的观测数据源配置。规则在开始执行后以当前配置为准，历史模板修改不改变已完成结果。

### 7.2 外部查询

| 数据源 | 请求 | 解析 |
| --- | --- | --- |
| Prometheus | `GET /api/v1/query?query=` | scalar/vector 的数值，按规则聚合 |
| Alertmanager | `GET /api/v2/alerts` | active/silenced/inhibited 过滤后再按 labels 本地匹配 |
| Elasticsearch | `POST /{index}/_search` | `hits.total.value` |

每个数据源使用页面保存的超时、TLS 校验和认证方式创建连接。连接器只抛出可映射的错误，不把认证信息拼入错误消息。

### 7.3 判定

```text
actual_value -> aggregate -> compare(operator, threshold) -> pass/violation
violation + severity=critical -> critical
violation + severity=warning/info -> warning
query failure -> error
```

风险评分：

```text
risk_score = round(sum(触发风险规则的权重) / sum(所有执行规则权重) * 100)
risk_score = min(100, risk_score)
```

### 7.4 运行状态优先级

1. 存在严重结果：`critical`
2. 存在风险结果：`warning`
3. 全部规则执行失败：`failed`
4. 部分规则执行失败：`partial`
5. 其余：`success`

## 8. 一致性与并发

- Worker 使用 `FOR UPDATE SKIP LOCKED` 领取运行，支持多副本。
- `heartbeat_at` 超过 15 分钟的 `running` 运行可被其他 Worker 重新领取，处理进程崩溃。
- Scheduler 使用 `next_run_at` 和任务行锁避免重复计划。
- 运行编号由 UTC 时间与随机串组成，并有数据库唯一约束。
- 问题指纹由稳定规则标识生成，问题表有唯一约束；并发插入冲突后转入更新分支。
- 通知投递去重条件为同一运行、同一渠道，避免重复创建消息。

## 9. 安全设计

- JWT 使用 HS256，生产密钥至少 32 字符。
- 密码使用 Argon2id，数据库不保存明文。
- Webhook 和钉钉签名密钥通过 SHA-256 派生 Fernet 密钥后加密。
- 角色校验在服务端依赖中执行。
- 数据库地址、JWT 和加密主密钥通过环境变量或 K8s Secret 提供；数据源凭据加密后存入 `integration_config`。
- 请求 ID 在响应中返回，并记录到审计和访问日志。
- 前端静态资源设置安全响应头；Ingress 配置 TLS 和请求速率限制。

## 10. 失败与恢复

| 故障 | 行为 | 恢复 |
| --- | --- | --- |
| Prometheus 超时 | 单规则 `error` | 后续运行自动重试 |
| Alertmanager 返回非法 JSON 配置 | 单规则 `error` | 修改规则后重试 |
| Elasticsearch 认证失败 | 单规则 `error` | 更新 Secret，重启 Worker 不必要 |
| Worker 崩溃 | 运行保持 running 直至租约过期 | 其他 Worker 重新领取 |
| Scheduler 重启 | 未处理计划仍保存在 DB | 下一轮扫描继续 |
| 通知失败 | 记录错误和重试时间 | 指数退避重试 |
| MySQL 不可用 | API readiness 失败，任务无法提交 | 恢复数据库后由编排重启 |

## 11. 性能与扩展

### 11.1 当前容量

MySQL 数据库队列适合同一企业内每秒低频率巡检和最多数百条规则/次。规则查询在单次运行内并行，外部系统吞吐和单次请求超时是主要瓶颈。

### 11.2 扩容方式

- API：按 HTTP QPS 水平扩容。
- Worker：按待执行运行数、运行时长和 CPU 扩容。
- Scheduler：通常 1 到 2 副本即可。
- MySQL：读副本用于查询，执行队列写入仍走主库。

### 11.3 后续演进触发条件

当单次巡检规则达到数千条、需要秒级调度、跨区域执行或长任务超过数分钟时，应引入独立消息队列和对象存储，并把规则执行拆为任务分片。

运行总览只读取本地数据库中的最近巡检和集成测试快照，不在页面请求中同步访问 Prometheus、Alertmanager 或 Elasticsearch。实时连通性测试保留在系统管理模块，避免外部依赖超时拖慢首页或让首页误报连接状态。

## 12. 平台自身可观测性

当前版本提供健康检查、结构化运行记录和访问日志。生产接入后建议补充 Prometheus 指标：

- `inspection_runs_total{status}`
- `inspection_run_duration_seconds`
- `inspection_pending_runs`
- `inspection_rule_errors_total{source}`
- `notification_delivery_failures_total{channel}`
- `http_request_duration_seconds`

API、Scheduler、Worker 应使用不同日志标签，便于定位慢查询、积压和通知重试。

## 13. 已知边界

- V1.0 单租户，不提供按业务系统隔离的数据权限。
- 规则执行采用即时查询；复杂 PromQL 的区间逻辑由规则自行表达。
- 通知为 Webhook 单向发送，不处理消息回调。
- 不提供自动数据库迁移，首次结构由 `database/init.sql` 创建。
- 不替代 Prometheus 的长期存储或 ELK 的日志检索能力。

