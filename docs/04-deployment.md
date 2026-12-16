# 智巡平台部署与运维文档

## 1. 部署拓扑

生产推荐拓扑：

```text
Ingress / WAF
  ├─ Vue Web (2+ replicas)
  └─ FastAPI API (2+ replicas)
MySQL 8 (主库，建议外部托管或高可用集群)
Worker (2+ replicas)
Scheduler (1 到 2 replicas)
Prometheus / Alertmanager / Elasticsearch (现有系统)
企业微信 / 钉钉 Webhook
```

API、Scheduler、Worker 使用同一后端镜像，仅启动命令不同。MySQL 是任务队列和业务数据的唯一状态源。

## 2. 环境要求

| 组件 | 最低建议 |
| --- | --- |
| CPU / 内存 | API 每个副本 0.1 CPU / 192MiB；Worker 每个副本 0.1 CPU / 192MiB |
| MySQL | MySQL 8.0 或 8.4，`utf8mb4`，建议独立高可用实例 |
| Python 本地开发 | 3.12+ |
| Node 本地开发 | 20+，推荐 22 |
| 浏览器 | Chrome/Edge 最新版 |
| 网络 | Worker 可访问 Prometheus、Alertmanager、Elasticsearch、企业微信或钉钉 |

## 3. Docker Compose 本地部署

### 3.1 准备配置

```powershell
Copy-Item .env.example .env
```

必须修改：

- `MYSQL_ROOT_PASSWORD`
- `MYSQL_PASSWORD`
- `JWT_SECRET`
- `WEBHOOK_ENCRYPTION_KEY`
- `INITIAL_ADMIN_PASSWORD`
- Prometheus、Alertmanager、Elasticsearch 地址

数据库用户名和密码保持 URL 安全字符；如包含特殊字符，需要编辑 `docker-compose.yml` 中对应 `DATABASE_URL` 并使用 URL 编码。

应用统一使用 UTC 存储时间。外部 MySQL 建议将服务端和会话时区设置为 `+00:00`；Cron 的本地时区由任务配置单独处理。

### 3.2 启动

```powershell
docker compose up -d --build
docker compose ps
```

首次启动时 MySQL 执行 `database/init.sql` 创建表、默认模板和每 6 小时巡检任务；后端首次启动根据环境变量创建管理员。

访问 `http://localhost:8080`。API 文档通过 `http://localhost:8080/api/v1/health/ready` 检查，直接后端文档在容器内部为 `http://backend:8000/docs`。

### 3.3 查看日志

```powershell
docker compose logs -f backend
docker compose logs -f scheduler
docker compose logs -f worker
```

### 3.4 停止

```powershell
docker compose down
```

`docker compose down -v` 会删除 MySQL 数据卷，只能在明确不需要数据时使用。

## 4. 本地源码开发

### 4.1 后端

#### 4.1.1 先区分两个环境变量模板

项目中有两个用途不同的模板：

| 模板 | 使用场景 | 数据库配置方式 |
| --- | --- | --- |
| 根目录 `.env.example` | Docker Compose 启动整个项目 | Compose 使用 `MYSQL_*` 自动拼接容器内数据库地址，不提供 `DATABASE_URL` |
| `backend/.env.example` | 在宿主机直接运行 FastAPI | 必须显式配置 `DATABASE_URL` |

如果把根目录 `.env.example` 复制成 `backend/.env`，后端不会使用其中的 `MYSQL_ROOT_PASSWORD`、`MYSQL_USER` 等变量，而且 `host.docker.internal` 也不适合宿主机上的后端。

本地后端应使用 `backend/.env.example`。如果已经有 `backend/.env`，不要直接覆盖，手动补充或替换其中的 `DATABASE_URL` 和相关配置。

#### 4.1.2 默认使用 SQLite

未设置 `DATABASE_URL` 时，后端默认使用：

```text
sqlite+aiosqlite:///./inspection.db
```

数据库文件路径相对于启动命令的当前目录。在 `backend` 目录运行 `uvicorn` 时，文件位置为 `backend/inspection.db`。默认 `AUTO_CREATE_TABLES=true`，应用启动时会自动创建 SQLite 表和演示数据。

项目约定在仓库根目录创建虚拟环境，目录结构如下：

```text
D:\project\AISmartInspection\
├─ .venv\
│  └─ Scripts\
│     └─ python.exe
├─ backend\
│  ├─ app\
│  └─ .env
└─ frontend\
```

因此 `backend` 下没有 `.venv` 是正常现象。不要重复创建 `backend/.venv`，进入 `backend` 后使用上级目录中的 Python：

```powershell
Set-Location D:\project\AISmartInspection
python -m venv .venv
.\.venv\Scripts\python -m pip install -r backend\requirements-dev.txt
$env:INTEGRATION_MOCK_MODE="true"
$env:EMBEDDED_SCHEDULER="true"
$env:EMBEDDED_WORKER="true"
Set-Location backend
..\.venv\Scripts\python -m uvicorn app.main:app --reload
```

检查虚拟环境是否存在：

```powershell
Test-Path D:\project\AISmartInspection\.venv\Scripts\python.exe
```

返回 `True` 表示根目录虚拟环境可用。如果当前在 `backend` 目录，也可以执行：

```powershell
..\.venv\Scripts\python --version
```

SQLite 适合单人或本地功能开发，不需要安装数据库服务。它不提供 MySQL 等价的并发行锁能力，因此不要将 SQLite 用于多 Worker、多副本或生产环境。

#### 4.1.3 切换为 MySQL

以下顺序适用于“MySQL 在宿主机或本机容器中运行，FastAPI 直接在宿主机运行”的本地开发模式。

**第 1 步：启动并初始化 MySQL**

如果本机已经安装 MySQL 8，先在项目根目录执行：

```powershell
mysql -h 127.0.0.1 -u root -p
```

进入 MySQL 客户端后初始化数据库：

```sql
source database/init.sql;
```

如果没有现成的 MySQL，可以启动一个仅用于本地开发的容器。请在项目根目录执行并修改密码：

```powershell
docker run --name ai-inspection-mysql-local `
  -e MYSQL_ROOT_PASSWORD="<root-password>" `
  -e MYSQL_DATABASE="ai_inspection" `
  -e MYSQL_USER="inspection" `
  -e MYSQL_PASSWORD="<database-password>" `
  -p 3306:3306 `
  -v "${PWD}\database\init.sql:/docker-entrypoint-initdb.d/01-init.sql:ro" `
  -v ai_inspection_mysql_local_data:/var/lib/mysql `
  -d mysql:8.4 `
  --character-set-server=utf8mb4 `
  --collation-server=utf8mb4_0900_ai_ci `
  --default-time-zone=+00:00
```

等待容器日志出现 `ready for connections`：

```powershell
docker logs ai-inspection-mysql-local
```

**第 2 步：创建本地后端环境变量文件**

首次配置时复制后端专用模板：

```powershell
Copy-Item backend\.env.example backend\.env
```

如果 `backend/.env` 已存在，不要覆盖，手工确认其中至少有下面这些配置：

```dotenv
APP_ENV=development
DATABASE_URL=mysql+aiomysql://inspection:replace-database-password@127.0.0.1:3306/ai_inspection?charset=utf8mb4
AUTO_CREATE_TABLES=false
AUTO_SEED=true
EMBEDDED_SCHEDULER=true
EMBEDDED_WORKER=true
INITIAL_ADMIN_USERNAME=admin
INITIAL_ADMIN_PASSWORD=replace-with-strong-initial-password
JWT_SECRET=replace-with-at-least-32-random-characters
WEBHOOK_ENCRYPTION_KEY=replace-with-an-independent-random-secret
```

需要重点修改：

- `DATABASE_URL` 中的用户名、密码、主机、端口和数据库名。
- 宿主机连接 MySQL 使用 `127.0.0.1`，不要写 Docker 内部服务名 `mysql`。
- 使用上一步容器默认用户时，用户名通常是 `inspection`。
- 密码包含 `@`、`:`、`/`、`#`、`%` 等 URL 特殊字符时，必须做 URL 编码。
- 已执行 `database/init.sql` 时保持 `AUTO_CREATE_TABLES=false`。
- 使用空 MySQL 数据库、不执行初始化 SQL 时，可以临时改为 `AUTO_CREATE_TABLES=true`。

例如数据库密码为 `abc123`，连接串应为：

```dotenv
DATABASE_URL=mysql+aiomysql://inspection:abc123@127.0.0.1:3306/ai_inspection?charset=utf8mb4
```

**第 3 步：启动后端**

先清理当前 PowerShell 会话中可能残留的 `DATABASE_URL` 覆盖值。环境变量的优先级高于 `backend/.env`：

```powershell
Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
Set-Location backend
..\.venv\Scripts\python -m uvicorn app.main:app --reload
```

必须从 `backend` 目录启动，这样 Pydantic Settings 才会读取 `backend/.env`，Python 也能正确导入 `app` 包。

**第 4 步：验证 MySQL 连接**

访问：

```text
http://127.0.0.1:8000/api/v1/health/ready
```

返回 `{"status":"ready"}` 表示 FastAPI 已连接 MySQL。随后可用 `INITIAL_ADMIN_USERNAME` 和 `INITIAL_ADMIN_PASSWORD` 登录。

注意：

- `INITIAL_ADMIN_USERNAME` 和 `INITIAL_ADMIN_PASSWORD` 只用于首次创建管理员。数据库中已经存在同名用户时，修改 `.env` 不会覆盖已有密码。
- `backend/.env` 已包含真实密码时不要提交到 Git。
- SQLite 数据保存在 `backend/inspection.db`，MySQL 数据保存在 MySQL 数据目录或容器卷中，两者互不影响。
- 如果修改 `backend/.env` 后没有生效，确认启动目录是 `backend`，并检查当前 PowerShell 是否设置了同名环境变量。

已有管理员密码与 `.env` 不一致时，在 `backend` 目录重置：

```powershell
# 交互输入并确认新密码
..\.venv\Scripts\python -m app.cli reset-password admin

# 直接使用当前 backend/.env 中的 INITIAL_ADMIN_PASSWORD
..\.venv\Scripts\python -m app.cli reset-password admin --from-env
```

重置命令只修改指定用户的密码并记录审计日志，不会创建用户，也不会修改其他配置。

#### 4.1.4 切回 SQLite

如果 MySQL 地址只通过当前 PowerShell 会话设置，清除环境变量后重启后端：

```powershell
Remove-Item Env:DATABASE_URL
$env:AUTO_CREATE_TABLES="true"
```

如果 `backend/.env` 中配置了 `DATABASE_URL`，删除或注释该行。重启后应用会重新使用 `backend/inspection.db`。

SQLite 与 MySQL 使用完全独立的数据，切换数据库不会自动迁移历史巡检记录、模板、任务或用户。需要在环境间迁移数据时，应通过正式的导出、转换和导入流程完成。

### 4.2 前端

```powershell
Set-Location frontend
npm install
npm run dev
```

Vite 将 `/api` 代理到 `http://localhost:8000`。

## 5. MySQL 初始化与升级

### 5.1 首次初始化

```powershell
mysql -h <host> -u <admin_user> -p < database/init.sql
```

脚本具备基本幂等性：已存在的用户名、模板编码和同名默认规则不会重复插入。

### 5.2 生产自动建表

生产必须设置：

```text
AUTO_CREATE_TABLES=false
```

V1.0 首次结构由初始化 SQL 管理。后续版本应采用版本化迁移，升级流程建议：

1. 备份数据库并验证恢复。
2. 在测试库执行迁移。
3. 评估索引和锁对在线业务影响。
4. 发布 Scheduler/Worker 停机窗口。
5. 执行迁移、升级 API、恢复工作进程。

当前仓库尚未接入 Alembic；增量结构脚本位于 `database/migrations/`。已有数据库升级时按版本顺序执行尚未应用的 SQL。例如增加页面化数据源配置：

```powershell
mysql -h 127.0.0.1 -u root -p ai_inspection
```

进入 MySQL 客户端后执行：

```sql
source database/migrations/002_integration_config.sql;
```

该迁移只新增 `integration_config` 表，不修改已有表。后端启动后会按源码类型补齐三条配置记录；环境变量仅在记录不存在时作为初始值。

支持钉钉机器人自定义关键词的迁移：

```sql
source database/migrations/003_notification_channel_keyword.sql;
```

该迁移只给 `notification_channel` 增加可空字段 `dingtalk_keyword`，不修改已有渠道和密文。

增加告警初筛与巡检报告：

```sql
source database/migrations/005_alert_triage_and_reports.sql;
```

该迁移只新增 `alert_record` 和 `inspection_report` 两张表。

扩展默认综合巡检规则的迁移：

```sql
source database/migrations/004_platform_comprehensive_rules.sql;
```

该迁移会向 `platform-core` 模板补充缺失的 Node 主机、Kubernetes Pod 和数据中间件规则；同名已有规则保持不变。

默认规则依赖以下 Prometheus 指标：

| 检查范围 | 所需指标来源 |
| --- | --- |
| Node CPU、内存、磁盘、inode | `node-exporter` |
| Kubernetes Pod 状态和容器重启 | `kube-state-metrics` |
| MySQL 可用性 | `mysqld-exporter`，指标 `mysql_up` |
| Redis 可用性 | `redis_exporter`，指标 `redis_up` |
| Kafka 状态 | `kafka_exporter`，指标 `kafka_brokers`、`kafka_topic_partition_under_replicated_partition` |

## 6. Kubernetes 部署

### 6.1 准备镜像

```powershell
docker build -t registry.example.com/ai-inspection/backend:0.1.0 backend
docker build -t registry.example.com/ai-inspection/frontend:0.1.0 frontend
docker push registry.example.com/ai-inspection/backend:0.1.0
docker push registry.example.com/ai-inspection/frontend:0.1.0
```

替换 `deploy/k8s/backend.yaml`、`worker.yaml`、`scheduler.yaml` 和 `frontend.yaml` 中的镜像地址。

### 6.2 准备 Secret

不要直接提交真实 Secret。推荐使用现有密钥管理系统创建：

```powershell
kubectl -n ai-inspection create secret generic ai-inspection-secret `
  --from-literal=DATABASE_URL='mysql+aiomysql://user:password@mysql.example:3306/ai_inspection?charset=utf8mb4' `
  --from-literal=JWT_SECRET='<32+ random characters>' `
  --from-literal=WEBHOOK_ENCRYPTION_KEY='<independent random secret>' `
  --from-literal=INITIAL_ADMIN_USERNAME='admin' `
  --from-literal=INITIAL_ADMIN_PASSWORD='<strong initial password>'
```

`deploy/k8s/secret.example.yaml` 仅用于说明字段，不包含在 Kustomization 中。

### 6.3 修改配置

编辑 `deploy/k8s/configmap.yaml`：

- Prometheus、Alertmanager、Elasticsearch 的集群内地址。
- `FRONTEND_BASE_URL`。
- `CORS_ORIGINS`。
- 所有示例域名。

数据库必须已执行 `database/init.sql`；从旧版本升级时还必须执行 `database/migrations/` 中未应用的脚本。

Prometheus、Alertmanager 和 Elasticsearch 的环境变量用于首次启动时初始化数据库记录。记录创建后以“系统管理 → 观测数据源”页面配置为准，修改环境变量不会覆盖已有记录。凭据使用 `WEBHOOK_ENCRYPTION_KEY` 同源密钥加密，所有 API 和 Worker 实例必须持有相同密钥。

### 6.4 部署

```powershell
kubectl apply -k deploy/k8s
kubectl -n ai-inspection get pods,svc,ingress
kubectl -n ai-inspection logs deploy/ai-inspection-api
```

首次部署顺序建议：

```powershell
kubectl apply -f deploy/k8s/namespace.yaml
kubectl apply -f deploy/k8s/configmap.yaml
kubectl apply -k deploy/k8s
```

执行最后一步前必须按 6.2 创建 `ai-inspection-secret`，不能直接使用示例值。

## 7. 配置项

| 环境变量 | 必填 | 说明 |
| --- | --- | --- |
| `DATABASE_URL` | 是 | SQLAlchemy 异步连接串 |
| `JWT_SECRET` | 是 | JWT 签名密钥，生产至少 32 字符 |
| `WEBHOOK_ENCRYPTION_KEY` | 生产必填 | Webhook 加密密钥，应独立于 JWT |
| `INITIAL_ADMIN_USERNAME` | 是 | 首次管理员用户名 |
| `INITIAL_ADMIN_PASSWORD` | 生产必填 | 强初始密码 |
| `AUTO_CREATE_TABLES` | 是 | 生产 `false` |
| `AUTO_SEED` | 是 | 是否补齐默认管理员/模板 |
| `EMBEDDED_SCHEDULER` | 是 | 生产 `false` |
| `EMBEDDED_WORKER` | 是 | 生产 `false` |
| `PROMETHEUS_URL` | 否 | Prometheus 初始地址；首次初始化后以页面配置为准 |
| `PROMETHEUS_BEARER_TOKEN` | 否 | Prometheus Bearer Token |
| `ALERTMANAGER_URL` | 否 | Alertmanager 初始地址；首次初始化后以页面配置为准 |
| `ALERTMANAGER_BEARER_TOKEN` | 否 | Alertmanager Bearer Token |
| `ELASTICSEARCH_URL` | 否 | Elasticsearch 初始地址；首次初始化后以页面配置为准 |
| `ELASTICSEARCH_USERNAME` | 否 | ES 用户名 |
| `ELASTICSEARCH_PASSWORD` | 否 | ES 密码 |
| `ELASTICSEARCH_API_KEY` | 否 | ES API Key，配置后优先于用户名密码 |
| `INTEGRATION_TIMEOUT_SECONDS` | 否 | 外部请求超时，默认 8 秒 |
| `INTEGRATION_MOCK_MODE` | 否 | 生产必须 `false` |
| `INTEGRATION_TRUST_ENV` | 否 | 是否让观测源请求使用系统代理，默认 `false`；只有内部观测源必须通过代理访问时才开启 |
| `SCHEDULER_POLL_SECONDS` | 否 | 调度扫描周期，默认 30 秒 |
| `WORKER_POLL_SECONDS` | 否 | Worker 空闲轮询，默认 3 秒 |
| `WORKER_STALE_MINUTES` | 否 | 运行心跳超时，默认 15 分钟 |
| `NOTIFICATION_MAX_ATTEMPTS` | 否 | 通知最大尝试次数，默认 5 |
| `FRONTEND_BASE_URL` | 是 | 通知详情链接的公开地址 |
| `CORS_ORIGINS` | 是 | 允许的前端 Origin，逗号分隔 |

## 8. 网络与安全

- Web 只通过 HTTPS Ingress 暴露；API 不直接暴露公网。
- MySQL 只允许 API/Worker/Scheduler 所在网络访问。
- Worker 出站只允许 Prometheus、Alertmanager、Elasticsearch 和企业微信/钉钉域名。
- Prometheus、Alertmanager、Elasticsearch 建议使用专用只读账号或 API Token。
- 登录接口应在 Ingress/WAF 上配置 IP 或用户限流；当前应用层没有分布式登录锁定。
- K8s 容器以非 root 运行，只读根文件系统，并丢弃 Linux capabilities。

## 9. 调度与扩缩容

### 9.1 Scheduler

保持 1 副本最稳妥。若多副本，数据库行锁会避免重复生成同一计划，但需要确保 MySQL `SELECT ... FOR UPDATE SKIP LOCKED` 行为正常。

### 9.2 Worker

可按运行积压扩容。每条运行可能包含多个并行外部查询，建议按外部系统吞吐和 `WORKER_STALE_MINUTES` 评估副本数量。

### 9.3 API

API 无本地会话状态，可直接水平扩容。所有副本必须使用相同 JWT 和 Webhook 加密密钥。

## 10. 备份、恢复与保留

### 10.1 备份

至少备份：

- `inspection_run`
- `inspection_result`
- `inspection_issue`
- `inspection_template`
- `inspection_rule`
- `inspection_task`
- 用户、数据源配置密文、通知渠道密文和审计日志

数据源凭据和通知渠道密文恢复时必须使用相同 `WEBHOOK_ENCRYPTION_KEY`，否则无法解密。

### 10.2 恢复演练

每季度在隔离环境执行一次恢复，验证：

- 管理员可登录。
- 任务下次执行时间正确。
- 历史运行和问题详情可查。
- 通知渠道测试消息可发送。

### 10.3 数据保留

建议巡检明细在线保留 180 天，运行摘要和问题轨迹保留一年以上。清理前应先归档并确认审计要求。

## 11. 监控与告警

平台自身应被纳入监控：

- API：5xx 比例、延迟、就绪探针失败。
- MySQL：连接数、慢查询、锁等待、磁盘。
- Scheduler：最近扫描时间、计划积压。
- Worker：待执行运行数、执行时长、错误率、心跳过期运行。
- 通知：投递失败数、重试积压。
- 外部观测系统：连接延迟、认证失败。

## 12. 故障排查

### 12.1 302/401/403

- 401：检查 JWT 是否过期，前后端系统时间是否准确。
- 403：检查用户角色和接口权限矩阵。
- 登录后立即失效：确认所有 API 副本 `JWT_SECRET` 一致。

### 12.2 巡检一直 pending

1. 检查 Worker Pod 是否运行。
2. 查看 Worker 日志是否有数据库连接错误。
3. 检查 `inspection_run.status` 与 `created_at`。
4. 确认生产环境没有误将 Worker 关闭。

### 12.3 巡检结果全部 error

1. 调用 `/api/v1/integrations/status` 查看连通性。
2. 从 Worker Pod 内测试 Base URL。
3. 检查 PromQL、Alertmanager JSON 和 ES Query DSL。
4. 检查 Elasticsearch 账号权限和时间字段映射。

### 12.4 通知发送失败

1. 用通知渠道“测试”按钮验证 Webhook。
2. 检查机器人是否被移出群、是否超出频率限制。
3. 钉钉自定义机器人启用加签时必须配置对应 Secret。
4. 钉钉提示“关键词不匹配”时，在通知渠道编辑页填写机器人安全设置中的同一个关键词；系统会自动加入测试消息和巡检通知。
5. 检查 `notification_delivery.last_error` 和 `attempt_count`。

### 12.5 数据库初始化失败

- 确认 MySQL 版本为 8.0+。
- 确认账户有创建表和写入初始化数据权限。
- 检查 `database/init.sql` 的编码为 UTF-8。
- 不要在生产直接重复执行未经确认的破坏性脚本；初始化脚本本身不删除表。

### 12.6 本机 telnet 可通，但页面测试超时

- `telnet host port` 只检查 TCP 建连；页面测试检查 DNS、TCP、HTTP 请求和认证。
- 请求由 FastAPI/Worker 进程发起，不是浏览器发起。使用容器部署时，应分别从 API/Worker 容器测试目标。
- 系统代理可能接管 `httpx` 对内部 IP 的请求。观测源连接默认设置 `INTEGRATION_TRUST_ENV=false`，不读取 Windows 系统代理或 `HTTP_PROXY` 环境变量。
- 只有观测源确实必须经过代理访问时，才设置 `INTEGRATION_TRUST_ENV=true`；此时应由代理或 `NO_PROXY` 正确排除内网地址。
- 升级后需要重启后端进程。开发模式使用 `--reload` 时也应在页面重新点击“测试连通性”。

