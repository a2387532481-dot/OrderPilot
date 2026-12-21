# OrderPilot API 与 MCP 契约规范（API Design · 评审定稿）

所有 REST API 挂载在 `/api/v1` 前缀下，健康检查位于 `/health`。

## 1. 认证、角色绑定与审计边界（强校验）

写操作通过请求头执行 **角色与令牌严格 AND 绑定校验**（默认值见 `.env.example`）：
- `X-User-Role`：`operator`（普通客服/运营）或 `approver`（审批主管）
- `X-Auth-Token`：必须与所声明角色严格匹配（`operator` 仅接受 `DEMO_OPERATOR_TOKEN`，`approver` 仅接受 `DEMO_APPROVER_TOKEN`，禁止跨角色混用令牌）
- `X-User-Id`：操作人标识（必填且需为非空合法标识；未传或非法返回 `401/403`）
- **硬边界**：
  - `POST /api/v1/reship-requests` 允许合法 `operator` / `approver` 调用，**服务端强制使用校验通过的 `X-User-Id` 写入 `requested_by`**，忽略客户端请求体中的伪造来源字段；仅允许生成 `pending` 状态。
  - `POST /api/v1/reship-requests/{request_id}/approve` 与 `/reject` **必须**同时满足 `X-User-Role == approver` 且 `X-Auth-Token == DEMO_APPROVER_TOKEN`，否则返回 `403 Forbidden`。
  - 演示前端提供「当前身份切换（客服运营 / 审批主管）」控件，自动携带对应合法角色头。

## 2. 统一错误响应与引擎模式映射

### 统一错误格式
```json
{
  "error": {
    "code": "DUPLICATE_RESHIP_REQUEST",
    "message": "订单 ORD001 已存在待审批或已批准的补发申请，禁止重复创建",
    "details": {}
  }
}
```

### `LLM_MODE` 三态与运行态统一映射（`/health` 与 `/assistant/chat*` 字段名完全统一）
| `LLM_MODE` | 密钥情况 | `engine_mode` | `model_name` | 行为 |
| :--- | :--- | :--- | :--- | :--- |
| `auto` | 已配置 `LLM_API_KEY` | `real_llm` | `LLM_MODEL`（如 `deepseek-chat`） | 调用真实 OpenAI 兼容 API（失败时按策略记录并可降级或报错） |
| `auto` | 未配置 `LLM_API_KEY` | `mock_fallback` | `deterministic-planner` | 使用确定性本地编排引擎，所有业务数据与落库仍为真实执行 |
| `real` | 已配置 `LLM_API_KEY` | `real_llm` | `LLM_MODEL` | 强制走真实 LLM，不静默降级 |
| `real` | 未配置 `LLM_API_KEY` | — | — | 对话请求返回 `503 Service Unavailable`（`LLM_UNAVAILABLE`） |
| `mock` | 任意 | `mock_fallback` | `deterministic-planner` | 强制走确定性本地编排引擎 |

## 3. REST API 端点清单

### 3.1 系统与健康检查
- `GET /health`
  - 返回：`{ "status": "ok", "database": "connected", "llm_mode": "auto", "engine_mode": "real_llm | mock_fallback", "model_name": "deepseek-chat | deterministic-planner", "loaded_skills": ["order-exception-triage", "reship-risk-control"] }`

### 3.2 订单与物流接口
- `GET /api/v1/orders`
  - 查询参数：`status`、`channel`、`exception_only`（bool）、`search`、`limit`（默认 50，最大 100）、`offset`（默认 0）
  - 返回：`{ "items": [OrderSummary...], "total": 32 }`
- `GET /api/v1/orders/{order_no}`
  - 返回订单主信息、`items` 商品明细、`logistics` 物流信息、`exception` 实时异常诊断结果、`reship_requests` 历史补发记录。未找到返回 `404`。
- `GET /api/v1/orders/{order_no}/logistics`
  - 返回物流详情 + 按可配置规则计算的异常分析。
- `GET /api/v1/orders/{order_no}/exception`
  - 返回 `OrderExceptionResult`（异常类型统一 5 类枚举：`unshipped_timeout` / `transit_stalled` / `customs_hold` / `carrier_exception` / `package_lost`，无异常为 `null`）。

### 3.3 补发申请与人工审批接口
- `GET /api/v1/reship-requests`
  - 查询参数：`status`（`pending`/`approved`/`rejected`）、`order_no`、`limit`、`offset`
  - 返回：`{ "items": [ReshipRequestDetail...], "total": N }`
- `POST /api/v1/reship-requests`（需合法 `operator` 或 `approver` 身份头）
  - 请求体：`{ "order_no": "ORD001", "reason": "超过72小时未发货，客户申请优先补发" }`（`requested_by` 强制由服务端 `X-User-Id` 写入）
  - 校验：订单存在且未取消；防重索引 + `IntegrityError` 捕获统一返回 `409 Conflict` (`DUPLICATE_RESHIP_REQUEST`)。
  - 返回：`201 Created` + `ReshipRequestDetail`。
- `POST /api/v1/reship-requests/{request_id}/approve`（严格要求 `approver` 角色 + 令牌）
  - 请求体：`{ "comment": "核实物流停滞属实，批准安排补发" }`
  - 仅 `pending` 状态允许审批；否则返回 `409 Conflict`。
- `POST /api/v1/reship-requests/{request_id}/reject`（严格要求 `approver` 角色 + 令牌）
  - 请求体：`{ "comment": "物流今日已更新派送，暂不补发" }`

### 3.4 多 Agent 对话与任务编排接口（同步 + SSE 实时流式）
- `POST /api/v1/assistant/chat`（同步完整响应，适合 API 集成与自动化测试）
- `POST /api/v1/assistant/chat/stream`（`text/event-stream` SSE 实时流式响应，供前端实时渲染每一步多 Agent 轨迹）
  - 请求体（两者一致）：
    ```json
    {
      "message": "我的订单 ORD001 三天没有发货了，帮我看看并评估是否需要补发",
      "session_id": "optional-session-id",
      "allow_reship_proposal": true
    }
    ```
  - SSE 事件类型：`event: start`（返回 `session_id`, `root_task_id`, `engine_mode`, `model_name`）、`event: step`（每完成一个 Agent 步骤推送单条 `AgentStepSummary`）、`event: final`（推送完整最终响应体）、`event: error`（错误结构体）。
  - 完整响应体结构：
    ```json
    {
      "session_id": "sess_xxx",
      "root_task_id": "task_xxx",
      "engine_mode": "real_llm | mock_fallback",
      "model_name": "deepseek-chat | deterministic-planner",
      "intent": "order_exception_and_reship",
      "applied_skills": ["order-exception-triage", "reship-risk-control"],
      "reply": "结构化中文最终答复...",
      "steps": [
        {
          "task_id": "...",
          "agent_name": "OrderAgent",
          "task_type": "order_lookup",
          "tool_name": "query_order",
          "status": "completed",
          "duration_ms": 12,
          "summary": "已查询订单 ORD001，状态 pending_shipment...",
          "data": {}
        }
      ],
      "created_reship_request": {
        "id": 1,
        "request_no": "RSP-20261221-A3F9C012",
        "order_no": "ORD001",
        "status": "pending",
        "risk_level": "medium",
        "reason": "...",
        "created_at": "2026-12-21T12:00:00Z"
      },
      "recommendations": ["建议人工核验仓库库存后审批补发申请"]
    }
    ```
    （未创建补发单时 `created_reship_request` 为 `null`）
- `GET /api/v1/agent-tasks`：分页查询多 Agent 任务树。
- `GET /api/v1/agent-logs`：查询工具调用日志（支持 `agent_name`、`tool_name`、`status`、`task_id`、`limit`、`offset`）。

### 3.5 运营与效能看板接口
- `GET /api/v1/dashboard/metrics`
  - 返回真实聚合统计：
    - `total_orders`、`exception_orders`、`pending_approvals`、`approved_reships`、`rejected_reships`
    - `channel_breakdown`（各渠道订单数与异常数）
    - `exception_breakdown`（严格对齐 5 类枚举：`unshipped_timeout` / `transit_stalled` / `customs_hold` / `carrier_exception` / `package_lost`）
    - `agent_metrics`（总任务数、工具调用总数、工具调用成功率、平均耗时 ms、各 Agent 调用分布）

## 4. MCP Server 工具契约（stdio，复用 Service，与 REST 对称）

权限声明：本地 stdio MCP Server 视为受控内部协议入口，其写操作仅限于以 `requested_by="mcp_client"`（或调用方传入标识前缀 `mcp:`）创建状态为 `pending` 的补发申请，**严禁提供审批/改订单状态工具**，同样强制执行 Service 层防重与合法性校验。

暴露 6 个标准化业务工具：
1. `list_orders(status: str | None = None, channel: str | None = None, exception_only: bool = False, search: str | None = None, limit: int = 20)` — 检索订单列表与异常概览
2. `query_order(order_no: str)` — 查询订单详情与商品明细
3. `query_logistics(order_no: str)` — 查询物流状态与最近轨迹
4. `check_order_exception(order_no: str)` — 按可配置阈值规则诊断订单与物流异常
5. `create_reship_request(order_no: str, reason: str, requested_by: str = "mcp_client")` — 创建「待审批」补发申请（不绕过审批，防重复创建）
6. `query_agent_logs(limit: int = 20, agent_name: str | None = None, tool_name: str | None = None, status: str | None = None, task_id: str | None = None)` — 查询 Agent 与工具执行追踪日志
