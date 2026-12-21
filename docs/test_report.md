# OrderPilot 测试与验收报告（Test Report）

> 生成时间：2026-12-21  
> 测试环境：Windows · Python 3.13.7 · Node.js v24.15.0 · SQLite (WAL + Foreign Keys ON) · Pytest 9.2.0

## 1. 自动化测试结果总览

执行命令：
```powershell
.\.venv\Scripts\pytest.exe -v
```

**实测结果：`17 passed in 2.68s`（全部通过，零失败，零警告）**

| 测试模块 | 用例数 | 结果 | 覆盖重点 |
| :--- | :---: | :---: | :--- |
| `tests/test_api.py` | 7 | PASS | `/health` 与 Skill 加载、SQLite 外键与 WAL 强制生效、32 笔多渠道订单与 5 类异常判定、防 `requested_by` 伪造、同订单防重复补发（前置检查 + DB 部分唯一索引 `IntegrityError`）、角色-令牌 AND 强绑定审批、驳回后重提、脱敏函数与看板统计 |
| `tests/test_agent_workflow.py` | 5 | PASS | 多 Agent 完整协作链（Supervisor → Order → Logistics → AfterSales → Response）、重复补发风控拦截、全局异常巡检与待办查询、`POST /api/v1/assistant/chat/stream` SSE 实时事件流、`LLM_MODE=real` 无 Key 严格 503、Tool Calling 失败自动降级 JSON 规划 |
| `tests/test_mcp_server.py` | 1 | PASS | 官方 Python MCP SDK v2 `stdio_client` 拉起真实 `mcp_server/server.py` 子进程，完成 6 工具发现与全部 6 个工具真实调用、防重与 `agent_logs` 审计落库 |
| `tests/test_review_fixes.py` | 4 | PASS | 独立 Code Review 回归：异常诊断与补发单风险等级统一、全接口 UTC 时区一致序列化、流式编排中途异常根任务自动标记 `failed`、HTTP 401 客户端错误不无效重试 |

## 2. 前端生产构建验收

执行命令：
```powershell
cd frontend && npm run build
```

**实测结果：TypeScript 严格模式校验与 Next.js 15 生产构建通过**
- `/`（智能协作工作台）：静态壳 + 全量真实 API / SSE 实时流
- `/operations`（审批与订单中心）：补发审批队列 + 异常订单排查 + 详情抽屉
- `/dashboard`（运营与效能看板）：KPI 聚合 + 渠道与异常分布 + Agent/MCP 追踪日志

## 3. 真实大模型端到端联调验收

- **接入配置**：通过本地 `.env` 接入 OpenAI 兼容 API（`LLM_MODE=auto`，模型 `gpt-6.1-sol`，密钥隔离于 `.gitignore`）。
- **实测结果**：
  - `GET /health` 返回 `engine_mode: "real_llm"`、`model_name: "gpt-6.1-sol"`。
  - `POST /api/v1/assistant/chat` 端到端联调（排查 `ORD002` 物流停滞）：
    - `SupervisorAgent` 原生 **Tool Calling** 成功触发（`used_tool_calling=True`, `fallback_reason=None`），准确识别意图 `logistics_exception`；
    - `OrderAgent`（7ms）与 `LogisticsAgent`（2ms）完成真实数据库查询与异常诊断；
    - `ResponseAgent` 接收已脱敏业务事实（如运单号脱敏为 `TRK2****02OP`），生成客观、防幻觉、严格遵守业务 SOP 的中文诊断结论与建议。

## 4. 独立 Code Review 闭环记录（Advisor）

由独立 Code Reviewer 对 `backend/app/`、`mcp_server/`、`frontend/src/` 与 `tests/` 执行全面审查后，已完成以下闭环：
- **M1（已修复）**：统一异常诊断与补发单风险等级判定口径，并通过回归测试验证。
- **M2（已修复）**：全接口时间序列化统一经 `ensure_utc()` 规范化，消除跨时区展示偏差。
- **M3（已修复）**：`SupervisorAgent.run_stream` 增加 `try/except` 兜底，异常时将根任务更新为 `failed`。
- **低危优化（已修复）**：HTTP 4xx（非 429）不再无效重试；移动端补齐演示身份切换与引擎状态条；去除前端静态数字硬编码；消除 CLI 脚本 `SyntaxWarning`。
- **H1（演示边界声明）**：前端内置演示角色切换与默认演示 Token 仅用于本地作品演示，已在 `README.md` 与界面明确标注，生产环境需接入服务端会话/OAuth 认证。

## 4. 已知限制

1. 第一版仅使用本地 SQLite 与模拟多渠道电商数据，不直接连接外部生产 ERP 系统；真实对接时可基于 `backend/app/services/erp_adapter.py` 的 `ERPAdapter` 抽象扩展。
2. 演示环境的读接口（GET）默认开放以方便作品集快速浏览，生产部署应统一收敛到网关鉴权。
3. 本机未安装 Docker Desktop，仓库中的 `Dockerfile.backend`、`Dockerfile.frontend` 与 `docker-compose.yml` 按标准容器规范编写，建议在具备 Docker 环境的 Linux/macOS/Windows 宿主机构建验证。
