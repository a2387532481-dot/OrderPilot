# OrderPilot 任务板（TASK_BOARD）

> 维护者：Hub（Antigravity / Gemini）  
> 协作模式：三体多 Agent 协同（Hub 拆解验收 + Advisor Claude 架构/交互/代码审查 + Executor Codex 编码与测试）

## 阶段总览

| 阶段 | 名称 | 状态 | 责任分工 | 验收标准 |
| :--- | :--- | :--- | :--- | :--- |
| Phase 0 | 项目检查、架构契约与设计规范 | `done` | Hub + Advisor (Claude) | 架构、数据库、API、MCP、设计规范与双 Skill 文档完成并通过评审（已合入全部 12 项评审改进） |
| Phase 1 | 后端基础、ERP 模拟层与业务 API | `done` | Executor + Hub | 6 张表 + 32 笔多渠道仿真订单 + 全套业务 API + Pytest 单测全绿（7/7） |
| Phase 2 | LLM 接入、多 Agent 引擎与 MCP Server | `done` | Executor + Hub | 统一 OpenAI 兼容 Client（含本地兜底）、5 Agent 编排、SSE 实时流、MCP v2 stdio 6 工具实测全绿（13/13） |
| Phase 3 | 极简中文 AI 工作台前端 | `done` | Advisor (Claude) + Hub | 对话协作工作台（SSE 实时轨迹）、审批与订单中心、运营与效能看板全接真实 API，Next.js 构建通过 |
| Phase 4 | 代码审查、容器部署与终验交付 | `done` | Advisor (Claude) + Hub | 独立 Code Review 闭环修复（M1/M2/M3 及低危项）、17/17 Pytest 全绿、Docker/启动脚本与 README/测试报告交付完成 |

## 详细任务清单

```json
[
  {
    "task_id": "TASK-001",
    "phase": "Phase 0",
    "agent": "Hub + Advisor (Claude)",
    "objective": "建立项目基础文档、架构契约、数据库设计、API/MCP 契约、设计规范与双 Skill 文档，并完成架构评审",
    "dependencies": [],
    "deliverables": [
      "TASK_BOARD.md",
      "AGENTS.md",
      "DECISIONS.md",
      "docs/architecture.md",
      "docs/database_design.md",
      "docs/api_design.md",
      "docs/design_system.md",
      "skills/order-exception-triage/SKILL.md",
      "skills/reship-risk-control/SKILL.md",
      "skills/orderpilot-ui-design/SKILL.md"
    ],
    "acceptance_criteria": [
      "所有核心契约文档落盘且无字段冲突",
      "Advisor (Claude) 完成架构与极简 UI 交互评审并合入改进建议"
    ],
    "status": "done"
  },
  {
    "task_id": "TASK-101",
    "phase": "Phase 1",
    "agent": "Executor (Codex)",
    "objective": "构建 FastAPI 后端骨架、SQLAlchemy 2.x 六表模型、ERP 模拟适配层与 30+ 条覆盖全场景的仿真电商订单数据脚本",
    "dependencies": ["TASK-001"],
    "deliverables": [
      "backend/requirements.txt",
      "backend/app/config.py",
      "backend/app/database/",
      "backend/app/schemas/",
      "backend/app/services/erp_adapter.py",
      "scripts/seed_data.py"
    ],
    "acceptance_criteria": [
      "执行 seed_data.py 可幂等初始化 30+ 订单与物流/审批/日志数据",
      "6 张表约束（含防重复有效补发约束）生效"
    ],
    "status": "in_progress"
  },
  {
    "task_id": "TASK-102",
    "phase": "Phase 1",
    "agent": "Executor (Codex)",
    "objective": "实现订单、物流、异常检测、补发申请、人工审批、执行日志与看板指标 Service 及 REST API，并编写完整 API 与数据库单测",
    "dependencies": ["TASK-101"],
    "deliverables": [
      "backend/app/services/",
      "backend/app/api/",
      "backend/app/main.py",
      "tests/test_api.py"
    ],
    "acceptance_criteria": [
      "FastAPI 后端独立启动并可访问 /health 与所有核心接口",
      "角色权限边界、防重复补发与审计日志通过 pytest 验证"
    ],
    "status": "pending"
  },
  {
    "task_id": "TASK-201",
    "phase": "Phase 2",
    "agent": "Executor (Codex)",
    "objective": "实现统一 OpenAI 兼容 LLM Client（支持 DeepSeek/中转站、Tool Calling 探测降级与本地确定性兜底）、Skill 运行时加载器与 5 个协作 Agent 编排引擎",
    "dependencies": ["TASK-102"],
    "deliverables": [
      "backend/app/llm/",
      "backend/app/core/skill_loader.py",
      "backend/app/agents/supervisor.py",
      "backend/app/agents/order_agent.py",
      "backend/app/agents/logistics_agent.py",
      "backend/app/agents/after_sales_agent.py",
      "backend/app/agents/response_agent.py",
      "backend/app/api/assistant.py",
      "docs/agent_workflow.md",
      "tests/test_agent_workflow.py"
    ],
    "acceptance_criteria": [
      "自然语言触发正确 Agent 路由与真实业务工具调用",
      "完整记录 agent_tasks 与 agent_logs，严格遵守最大步数与不绕过审批约束",
      "pytest 工作流测试全绿"
    ],
    "status": "pending"
  },
  {
    "task_id": "TASK-202",
    "phase": "Phase 2",
    "agent": "Executor (Codex)",
    "objective": "基于官方 Python MCP SDK 开发本地 stdio MCP Server，复用后端 Service 暴露标准电商业务工具并提供真实客户端发现与调用测试",
    "dependencies": ["TASK-201"],
    "deliverables": [
      "mcp_server/server.py",
      "docs/mcp_integration.md",
      "tests/test_mcp_server.py"
    ],
    "acceptance_criteria": [
      "MCP Server 可通过 stdio 正常启动",
      "外部 MCP 客户端自动化测试完成工具发现与 5 个核心工具调用"
    ],
    "status": "pending"
  },
  {
    "task_id": "TASK-301",
    "phase": "Phase 3",
    "agent": "Advisor (Claude) + Executor (Codex)",
    "objective": "开发 Next.js + TypeScript + Tailwind CSS 极简中文 AI 工作台前端，完整接入真实后端 API 并完成联调",
    "dependencies": ["TASK-202"],
    "deliverables": [
      "frontend/",
      "frontend/src/app/",
      "frontend/src/components/",
      "frontend/src/lib/api.ts"
    ],
    "acceptance_criteria": [
      "三大核心视图（AI 协作工作台、审批与订单中心、运营与效能看板）全接真实后端 API",
      "加载态、空状态、成功态与错误提示完整，无静态假数据",
      "npm run build 通过且前后端真实联调跑通"
    ],
    "status": "pending"
  },
  {
    "task_id": "TASK-401",
    "phase": "Phase 4",
    "agent": "Advisor (Claude) + Executor (Codex) + Hub",
    "objective": "执行独立代码审查与修复，补齐 Dockerfile、docker-compose、一键启动脚本、README 与真实测试报告，完成最终验收",
    "dependencies": ["TASK-301"],
    "deliverables": [
      "Dockerfile.backend",
      "Dockerfile.frontend",
      "docker-compose.yml",
      "scripts/start_dev.ps1",
      "scripts/demo_cli.py",
      "docs/test_report.md",
      "README.md"
    ],
    "acceptance_criteria": [
      "Code Review 高危/中危问题全部闭环修复",
      "全量 pytest 与前端 build 真实通过并记录于 test_report.md",
      "Git 仓库干净无密钥、无 SQLite 隐私文件或构建产物"
    ],
    "status": "pending"
  }
]
```
