# 电商订单多 Agent 自动化工作台（OrderPilot）

> 一套面向多渠道电商履约异常排查与受控售后补发审批的 AI Native 工作台，基于 Python、FastAPI、SQLite、官方 MCP SDK 与 Next.js 构建，支持 DeepSeek / 兼容 OpenAI 中转站接入、零配置本地运行与 Windows 桌面端独立窗口一键启动。

---

## 为什么做这个项目？（解决的核心业务痛点）

在实际多平台电商（天猫、京东、亚马逊、抖音海外、独立站等）客服与履约运营中，高频存在 **5 个典型痛点**：

1. **跨平台查单与异常处理极度耗时**：买家催单或物流卡顿时，运营/客服需在 ERP、多平台后台和快递系统之间反复切屏查订单、算超期时长、手工判定风险等级，重复劳动重、口径易不统一。
2. **直接把售后交给大模型容易“幻觉瞎编”或引发资损**：单模型容易编造物流进展或误承诺发货时间；如果让 AI 直接修改订单状态或自动补发，一旦误操作会直接造成库存与资金损失。
3. **高并发或多人协作下存在重复补发风险**：客服与系统工具同时跟进同一笔异常订单时，若缺乏底层唯一约束，容易重复提交补发单发重货。
4. **传统 AI Demo 偏“程序员视角”，一线业务同事用不起来**：界面堆满英文枚举、函数名、毫秒耗时和 JSON 代码，业务人员看不懂；但完全藏掉日志，研发又无法排查问题。
5. **内部业务能力难以安全复用给外部 AI 工具**：团队使用其他 AI 客户端/IDE 时，往往需要反复重写一套查单和售后接口，既重复造轮子又容易绕过权限控制。

### OrderPilot 如何逐一解决？

- **自然语言驱动多 Agent 协同闭环**：拆分 5 个职责隔离的 Agent（编排总控、订单查询、物流诊断、售后风控、事实汇总），将超时判定与金额风险评级下沉到确定性 Python 代码精确计算，业务规则抽离为可维护的 `SKILL.md` 运行时加载。
- **Human-in-the-Loop 审批硬边界 + 双重防重**：AI 严禁修改订单状态或自动生效补发，只能提交状态为 `pending` 的待审批补发单；通过「服务层前置查重 + SQLite 部分唯一索引 `uq_active_reship_per_order` + `IntegrityError` 捕获」双重阻止重复补发；审批接口强制校验「角色 + 令牌」绑定，杜绝越权审批与申请人伪造。
- **前后台分离的极简中文体验**：
  - **一线业务前台（零代码、纯中文）**：`/` 智能助手（实时 SSE 处理进度）、`/operations` 审批与订单中心、`/dashboard` 运营概览；
  - **独立「系统维护」技术台（`/maintenance`）**：低干扰收纳在左下角，集中展示大模型引擎状态、业务 Skill 清单、多 Agent 任务编排树、MCP 脱敏执行日志与外部平台接入状态。
- **官方 Python MCP Server（stdio）**：直接复用后端同一套 Service 暴露 6 个标准化业务工具（刻意不暴露审批与改状态工具），外部 AI 客户端即插即用且同样受防重与审计约束。
- **预留真实生产接入插槽**：抽象 `ERPAdapter` 适配层，并预留 **抖店飞鸽客服、抖店开放平台（发货 SLA 与退款互斥防资损）、吉客云 ERP** 接入骨架与文档（详见 [docs/integrations_guide.md](docs/integrations_guide.md)）。

---

## 系统架构

```mermaid
flowchart LR
    U["客服 / 运营 / 审批主管"] --> UI["Next.js 极简纯中文前台 (SSE 实时进度)"]
    DEV["研发 / 运维"] --> MAINT["独立「系统维护」技术台 (/maintenance)"]
    MCPClient["外部 MCP 客户端 / IDE"] -- "stdio" --> MCP["Python MCP Server (6 工具)"]
    UI --> API["FastAPI REST & SSE 服务"]
    MAINT --> API
    API --> SUP["Supervisor Agent (最大步数保护 + Skill 注入)"]
    SUP --> LLM["统一 OpenAI 兼容 Client (DeepSeek / 中转站 / 本地兜底)"]
    SUP --> AGENTS["Order / Logistics / After-sales / Response Agents"]
    AGENTS --> SVC["业务 Service 层 + ERPAdapter 抽象"]
    MCP --> SVC
    SVC --> DB[("SQLite (WAL + 外键强制 + 部分唯一防重索引)")]
    AGENTS -. "仅创建 pending 待审批单" .-> HITL["人工审批中心 (角色+令牌强绑定)"]
    HITL --> SVC
```

---

## 技术栈

| 层级 | 技术选型 | 说明 |
| :--- | :--- | :--- |
| 后端服务 | Python 3.11+ · FastAPI · Pydantic v2 | REST API 与 SSE 实时流式推送 |
| 数据持久化 | SQLite · SQLAlchemy 2.x | 6 张核心表、外键强制、WAL 并发、部分唯一防重索引 |
| 模型接入 | HTTPX（兼容 OpenAI Chat Completions） | 支持 DeepSeek / OpenAI / 兼容中转站 + Tool Calling 探测降级 + 无 Key 兜底 |
| MCP 协议 | 官方 Python MCP SDK (`mcp`) | 本地 stdio 传输，复用 Service 层，自带真实子进程端到端测试 |
| 前端界面 | Next.js 15 · React 19 · TypeScript · Tailwind CSS | 极简纯中文业务前台 + 独立「系统维护」技术台 |
| 桌面端启动 | Windows 一键无黑框独立窗口启动器 | 双击 `OrderPilot.vbs` 以独立桌面窗口运行，无浏览器地址栏 |
| 自动化测试 | Pytest · Pytest-Asyncio · FastAPI TestClient | 18 项端到端、安全边界、MCP 与回归测试全部通过 |

---

## 快速开始

### 1. 配置运行环境（可选接入 DeepSeek 或兼容中转站）

复制 `.env.example` 为 `.env`：

```powershell
Copy-Item .env.example .env
```

- **零配置本地体验（默认）**：保持 `LLM_MODE=auto` 且 `LLM_API_KEY=` 为空，无需任何密钥即可完整跑通真实数据库查询、多 Agent 协作、异常诊断、人工审批与 MCP 测试。
- **接入 DeepSeek 或 GPT 中转站**：填入 `LLM_BASE_URL`、`LLM_API_KEY`、`LLM_MODEL` 即可无缝切换真实大模型（`.env` 已被 `.gitignore` 排除，切勿提交密钥）。

### 2. 电脑端桌面应用一键启动（Windows）

```powershell
# 首次安装依赖与初始化 32 笔多渠道模拟数据
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\python.exe scripts\seed_data.py
cd frontend && npm install && npm run build && cd ..

# 方式 A：直接双击根目录 OrderPilot.vbs（无黑框独立桌面窗口）
# 方式 B：在 Windows 桌面创建快捷图标
.\scripts\create_desktop_shortcut.ps1

# 一键关闭桌面应用后台服务
.\scripts\stop_app.ps1
```

### 3. 开发模式一键启动与测试

```powershell
# 开发模式启动后端 (:8000) 与前端 (:3000)
.\scripts\start_dev.ps1

# 命令行端到端快速演示
.\.venv\Scripts\python.exe scripts\demo_cli.py

# 运行全量 18 项自动化测试（含真实 MCP stdio 子进程测试）
.\.venv\Scripts\pytest.exe -v
```

---

## 目录结构与核心文档

```text
OrderPilot/
├── backend/app/
│   ├── api/                # orders, reship, assistant(REST+SSE), logs, dashboard, webhooks
│   ├── agents/             # supervisor, order, logistics, after_sales, response
│   ├── llm/                # 统一 OpenAI 兼容客户端 + Tool Calling 降级 + 本地兜底
│   ├── services/           # erp_adapter + 订单/物流/补发/日志/指标服务
│   ├── integrations/       # 飞鸽客服 / 抖店开放平台 / 吉客云 ERP 预留接入骨架
│   ├── database/           # SQLite PRAGMA/WAL 会话管理 + 6 表 ORM 模型
│   └── core/               # 角色令牌绑定鉴权、日志与外发 PII 脱敏、SkillLoader
├── mcp_server/server.py    # 官方 Python MCP Server（stdio，6 个业务工具）
├── frontend/               # Next.js 极简纯中文前台 + 独立系统维护技术台
├── skills/                 # 业务异常排查 SOP、补发风控 SOP 与 UI 设计规范 Skill
├── scripts/                # 模拟数据、桌面应用启停、命令行演示脚本
├── tests/                  # 18 项全链路自动化测试
└── docs/                   # 完整架构、数据库、API、MCP、接入指南与实测报告
```

- 系统架构与决策：[docs/architecture.md](docs/architecture.md) · [DECISIONS.md](DECISIONS.md)
- 数据库与 API 契约：[docs/database_design.md](docs/database_design.md) · [docs/api_design.md](docs/api_design.md)
- 多 Agent 与 MCP 集成：[docs/agent_workflow.md](docs/agent_workflow.md) · [docs/mcp_integration.md](docs/mcp_integration.md)
- 飞鸽 / 抖店 / 吉客云接入指南：[docs/integrations_guide.md](docs/integrations_guide.md)
- 真实自动化测试报告：[docs/test_report.md](docs/test_report.md)

---

## 安全边界声明

- 本项目第一版使用本地 SQLite 与模拟多渠道电商数据，不连接任何未授权的企业生产系统；
- 前端内置的「客服运营 / 审批主管」演示身份切换与默认演示令牌仅用于本地功能演示，生产部署请接入企业 SSO（飞书/钉钉/企微）与 RBAC 鉴权，并严格按 [docs/integrations_guide.md](docs/integrations_guide.md) 完成退款互斥校验与幂等下推。
