# AGENTS.md — 研发协作与系统多 Agent 规范

## 一、研发侧三体多 Agent 协同机制

本项目采用三体多 Agent 协作模式推进研发：

| 角色 | 承担方 | 职责边界 |
| :--- | :--- | :--- |
| **Hub（总控与验收）** | Antigravity (Gemini) | 需求拆解、契约冻结、任务派单、跨模块集成、真实命令验收与任务板更新 |
| **Advisor（架构与交互/审查）** | Claude Code | 架构契约审查、极简中文 UI 交互与设计系统把关、独立安全与边界 Code Review |
| **Executor（主力编码与测试）** | Codex | 按单实现后端/多 Agent/MCP/前端模块、编写并执行自动化测试、根据审查清单定向修复 |

### 研发约束
1. 任何跨模块编码必须严格遵循 `docs/database_design.md` 与 `docs/api_design.md` 中的已冻结契约。
2. 禁止在任何代码、日志、测试或文档中写入真实 API Key；所有密钥仅通过本地 `.env` 注入。
3. 所有状态更新与测试结论必须以真实运行命令输出为依据，禁止虚构测试结果。

---

## 二、业务运行时多 Agent 职责映射（OrderPilot Core）

OrderPilot 业务执行层包含 5 个职责清晰的逻辑 Agent，统一通过结构化任务对象（`AgentTaskPayload` / `AgentStepResult`）通信：

| Agent | 模块路径 | 核心职责 | 允许调用的业务工具 |
| :--- | :--- | :--- | :--- |
| **Supervisor Agent** | `backend/app/agents/supervisor.py` | 识别用户意图、加载对应业务 Skill、规划子任务序列、控制最大执行步数（默认 8 步）与超时降级、汇总结果 | 编排与调度，不直接写数据库 |
| **Order Agent** | `backend/app/agents/order_agent.py` | 查询订单基础信息、渠道、商品明细与履约时间线 | `query_order`, `list_orders` |
| **Logistics Agent** | `backend/app/agents/logistics_agent.py` | 查询物流轨迹、承运商状态，按可配置规则识别未发货超时/在途停滞/清关异常 | `query_logistics`, `check_order_exception` |
| **After-sales Agent** | `backend/app/agents/after_sales_agent.py` | 依据 `reship-risk-control` Skill 校验补发资格与重复申请，创建「待审批」补发单；**严禁绕过审批或直接改写订单核心状态** | `create_reship_request`, `list_reship_requests` |
| **Response Agent** | `backend/app/agents/response_agent.py` | 仅基于工具与数据库返回的客观事实组织结构化中文答复与可执行建议；**严禁编造订单号、金额、物流或审批结论** | 无（纯基于事实汇总） |
