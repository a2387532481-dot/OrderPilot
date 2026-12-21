# OrderPilot 多 Agent 工作流说明（Agent Workflow）

## 1. 编排架构

OrderPilot 采用清晰的显式 Python 多 Agent 编排引擎（无黑盒魔法），每次请求均构建完整任务树（`agent_tasks`）与工具执行日志（`agent_logs`）：

```mermaid
sequenceDiagram
    participant U as 运营 / 客服
    participant S as SupervisorAgent
    participant O as OrderAgent
    participant L as LogisticsAgent
    participant A as AfterSalesAgent
    participant R as ResponseAgent
    participant DB as SQLite Service层

    U->>S: 我的订单 ORD001 三天没发货，帮我查下并申请补发
    Note over S: 加载 skills/order-exception-triage & reship-risk-control
    S->>O: query_order("ORD001")
    O->>DB: 真实查询订单与明细
    O-->>S: 结构化订单事实
    S->>L: inspect_logistics("ORD001")
    L->>DB: 真实查询物流并执行 5 类异常诊断
    L-->>S: 判定 unshipped_timeout (medium/high)
    S->>A: propose_reship("ORD001", reason)
    A->>DB: 校验风控与防重，仅创建 pending 补发单
    A-->>S: 返回申请单号 RSP-... (待人工审批)
    S->>R: 传入已脱敏真实事实汇总中文答复
    R-->>U: 结构化诊断结论 + 人工审批提醒
```

## 2. 双模式 LLM 引擎（支持 DeepSeek / GPT 中转站 / 零配置兜底）

- **`LLM_MODE=auto`（默认）**：检测到本地 `.env` 中配置了 `LLM_API_KEY` 时自动走真实 OpenAI 兼容接口（如 `https://api.deepseek.com/v1` 或兼容中转站）；未配置 Key 时平滑切换为本地确定性编排器，所有业务工具、数据库落库与审批依然真实执行。
- **Tool Calling 探测与降级**：在真实 LLM 模式下优先发起原生 Function Calling（`select_execution_plan`）；若中转模型不支持 `tools`，自动降级为结构化 JSON 路由解析。
- **`LLM_MODE=real`**：强制走真实 LLM，未配置密钥或请求失败时明确返回 `503 LLM_UNAVAILABLE`，不静默伪造。
- **`LLM_MODE=mock`**：强制离线确定性模式，便于 CI/自动化测试与无 Key 演示。

## 3. 实时流式推送（SSE）

前端工作台默认调用 `POST /api/v1/assistant/chat/stream`（`text/event-stream`），随着每个 Agent 完成执行，服务端实时推送 `start` → `step`（逐节点）→ `final` 事件，实现真正的多 Agent 协作过程实时可视化。
