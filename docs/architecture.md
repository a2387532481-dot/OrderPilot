# OrderPilot 系统架构设计（Architecture）

## 1. 系统定位

OrderPilot 是一个基于 **LLM + 多 Agent 协作 + Skill 策略注入 + MCP 工具协议 + 人工审批闭环** 的电商订单自动化工作台。核心业务闭环如下：

```mermaid
flowchart LR
    U["用户 / 运营客服"] --> UI["Next.js 极简中文 AI 工作台"]
    UI --> API["FastAPI REST API"]
    MCPClient["外部 MCP 客户端 / IDE"] --> MCP["Python MCP Server (stdio)"]
    API --> SUP["Supervisor Agent"]
    SUP --> SKILL["Skill Loader (业务 SOP 注入)"]
    SUP --> OA["Order Agent"]
    SUP --> LA["Logistics Agent"]
    SUP --> AA["After-sales Agent"]
    SUP --> RA["Response Agent"]
    OA --> SVC["业务 Service 层 + ERP Adapter"]
    LA --> SVC
    AA --> SVC
    MCP --> SVC
    SVC --> DB[("SQLite + SQLAlchemy 2.x")]
    AA -. "仅创建待审批申请" .-> HITL["人工审批中心 (Approver)"]
    HITL --> SVC
```

## 2. 分层与模块职责

1. **展示层（`frontend/`）**：Next.js (App Router) + TypeScript + Tailwind CSS，提供 AI 协作对话工作台、审批与订单中心、运营与 Agent 效能看板三大视图。
2. **协议接入层**：
   - `backend/app/api/`：提供标准化 REST API（订单、物流、异常检测、补发审批、多 Agent 对话、日志与指标看板）。
   - `mcp_server/server.py`：基于官方 Python `mcp` SDK 实现本地 stdio 协议的 MCP Server，**直接复用 `backend/app/services/`**，绝不重复实现业务逻辑。
3. **智能编排层（`backend/app/agents/` + `backend/app/llm/` + `backend/app/core/`）**：
   - `llm/`：统一 OpenAI 兼容客户端，支持 DeepSeek / OpenAI / 兼容中转站，含超时、重试、Tool Calling 探测降级以及无 Key 时的本地确定性兜底规划器。
   - `core/skill_loader.py`：读取 `skills/*/SKILL.md`，为对应 Agent 注入标准化业务规则。
   - `agents/`：Supervisor 负责意图识别、任务路由、步数限制（`AGENT_MAX_STEPS`）与任务树记录；Order / Logistics / After-sales 分别执行只读查询或受控建单；Response 仅依据结构化工具结果生成中文答复。
4. **领域服务与 ERP 适配层（`backend/app/services/`）**：
   - `erp_adapter.py`：抽象 `ERPAdapter` 接口（模拟外部多渠道 ERP 订单与物流同步能力），默认由 `SQLiteMockERPAdapter` 实现。
   - `order_service.py`、`logistics_service.py`、`reship_service.py`、`log_service.py`、`metrics_service.py`：承载核心校验、防重复补发、异常规则判定、审批流转与指标统计。
5. **持久化层（`backend/app/database/`）**：SQLAlchemy 2.x + SQLite（全部使用 ORM 或参数化查询，严禁 SQL 拼接）。

## 3. 安全与业务边界约束

- **数据隔离**：第一版仅操作本地模拟电商数据，不连接任何未授权的生产 ERP/店铺系统。
- **密钥隔离与 PII 脱敏**：API Key 仅通过环境变量读取；脱敏模块除过滤 `key` / `token` / `secret` / `authorization` 字段外，对日志中的 `customer_name` 做掩码（如 `张*`）、对 `tracking_no` 保留前 4 后 4 位。
- **LLM 外发最小化与工具入参硬校验**：向外部兼容 LLM 发送上下文时仅传递业务必需的最小脱敏字段（订单号、状态、SKU/商品名、金额、脱敏客户 ID、物流节点），绝不发送敏感配置或原始凭证；LLM 生成的所有工具参数必须由业务 Service 层执行存在性、状态合法性与防重硬校验。
- **审批硬边界**：Agent 严禁直接修改 `orders.status` 或自动批准补发；补发申请只能进入 `pending`，必须由具备 `approver` 角色的授权人员审批。
- **防幻觉约束**：所有业务事实以数据库与工具返回为准，Response Agent 不得编造订单、金额、运单号或异常结论。
- **执行保护**：强制限制单次编排最大步数（默认 8 步）、单工具超时（默认 15s）并持久化所有任务与工具执行记录到 `agent_tasks` / `agent_logs`。
