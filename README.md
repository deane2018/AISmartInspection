# 智巡 · AI 运维巡检平台

面向 Prometheus、Alertmanager、Elasticsearch（ELK）与 Kubernetes 场景的企业级主动巡检系统。平台将观测查询封装为巡检规则，支持手动与 Cron 定时巡检，统一沉淀执行记录、风险问题和审计轨迹。

## 已实现能力

- JWT 登录与管理員、运维工程师、只读用户三级 RBAC。
- Prometheus PromQL、Alertmanager 活跃告警、Elasticsearch 日志计数适配。
- 系统管理二级目录，可在页面配置观测数据源、测试真实连通性并管理通知渠道。
- 告警初筛模块同步 Alertmanager 告警，自动分类定级并支持人工确认或忽略。
- 巡检报告模块可将已完成巡检生成结构化报告并打印。
- 可视化运行总览、观测源健康检查、风险评分与近 7 日趋势。
- 巡检模板和规则管理，支持阈值、聚合方式、严重级别、权重与处置建议。
- 内置综合巡检模板覆盖 Node CPU/内存/磁盘/inode、Kubernetes Pod 和 MySQL、Kafka、Redis。
- 手动发起、Cron 定时调度、独立 Worker 执行、异常重试。
- 巡检记录与逐规则结果查询，问题自动归并和恢复。
- 企业微信、钉钉通知渠道，Webhook 加密存储与指数退避重试。
- 操作审计、请求 ID、健康检查与生产部署基线。

## 工程结构

```text
.
├─ backend/                 # FastAPI、SQLAlchemy、调度器与 Worker
├─ frontend/                # Vue 3、TypeScript、Vite
├─ database/init.sql        # MySQL 8 初始化脚本与演示数据
├─ deploy/k8s/              # Kubernetes 部署清单
├─ docs/                    # 产品、设计、接口、部署文档
├─ docker-compose.yml       # 本地一体化部署
├─ .env.example             # Docker Compose 环境变量模板
└─ backend/.env.example     # 本地后端环境变量模板（含 DATABASE_URL）
```

## 文档

- [产品需求文档](docs/01-product-requirements.md)
- [系统设计文档](docs/02-system-design.md)
- [接口文档](docs/03-api.md)
- [部署与运维文档](docs/04-deployment.md)

后端启动后可通过 `/docs` 查看由 FastAPI 生成的 OpenAPI 交互文档。

## 快速启动

### Docker Compose

```powershell
Copy-Item .env.example .env
# 修改 .env 中的数据库密码、JWT_SECRET、WEBHOOK_ENCRYPTION_KEY 和观测系统地址
docker compose up -d --build
```

访问 `http://localhost:8080`。初始账号由 `INITIAL_ADMIN_USERNAME` 指定，密码来自启动前配置的 `INITIAL_ADMIN_PASSWORD`，首次登录后应立即修改。

如果没有可连接的观测系统，可临时设置 `INTEGRATION_MOCK_MODE=true` 验证完整流程。Mock 数据仅用于开发验收，生产环境必须关闭。

### 本地开发

后端默认使用 SQLite，便于在没有 MySQL 的开发机上启动。如需使用本地 MySQL，请复制 `backend/.env.example` 为 `backend/.env`，并参考[部署文档的本地 MySQL 启动步骤](docs/04-deployment.md)。

```powershell
Set-Location D:\project\AISmartInspection
python -m venv .venv
.\.venv\Scripts\python -m pip install -r backend\requirements-dev.txt
$env:INTEGRATION_MOCK_MODE="true"
$env:INITIAL_ADMIN_PASSWORD="<your-local-development-password>"
Set-Location backend
..\.venv\Scripts\python -m uvicorn app.main:app --reload
```

虚拟环境位于项目根目录 `D:\project\AISmartInspection\.venv`，不是 `backend\.venv`。进入 `backend` 后通过 `..\.venv\Scripts\python` 使用根目录虚拟环境。

前端：

```powershell
Set-Location frontend
npm install
npm run dev
```

访问 `http://localhost:5173`。

`INITIAL_ADMIN_USERNAME` 和 `INITIAL_ADMIN_PASSWORD` 只在数据库中不存在该用户时创建管理员，不会覆盖已有账号密码。已有管理员忘记密码时，在 `backend` 目录执行：

```powershell
# 交互输入新密码
..\.venv\Scripts\python -m app.cli reset-password admin

# 或使用 backend/.env 中配置的 INITIAL_ADMIN_PASSWORD
..\.venv\Scripts\python -m app.cli reset-password admin --from-env
```

## 验证

```powershell
Set-Location backend
..\.venv\Scripts\python -m pytest -q
..\.venv\Scripts\python -m ruff check app

Set-Location ..\frontend
npm run build
npm audit --omit=dev
```

## 生产使用前必须完成

1. 更换初始管理员密码，使用独立强随机 `JWT_SECRET` 和 `WEBHOOK_ENCRYPTION_KEY`。
2. 通过 K8s Secret 注入数据库、JWT、Webhook 加密密钥和 Elasticsearch 凭据。
3. 将 `APP_ENV` 设置为 `production`，关闭 `INTEGRATION_MOCK_MODE`。
4. 对外入口启用 HTTPS、登录限流和网络访问控制。
5. 为 MySQL 配置备份、监控和恢复演练，明确巡检记录保留周期。
6. 在接生产前验证 PromQL、Alertmanager 标签与 Elasticsearch 索引字段。

