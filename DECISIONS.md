# 关键架构决策记录（DECISIONS / ADR）

## ADR-001：通用多渠道电商定位 + ERP 模拟适配层
- **背景**：现代电商运营普遍面临多平台（Amazon / Shopify / TikTok / Tmall / JD 等）与 ERP/WMS 数据割裂的问题。
- **决策**：保持 OrderPilot 为通用、开源标准的电商多 Agent 自动化工作台，不绑定特定厂商或企业名称；在服务层增加 `ERPAdapter` 抽象接口与 `SQLiteMockERPAdapter` 默认实现，模拟标准外部 ERP 订单与物流查询契约。
- **收益**：既保证第一版纯本地零外部依赖可运行，又具备清晰的真实 ERP/API 扩展点。

## ADR-002：兼容 OpenAI 协议的统一 LLM Client + 自动本地兜底引擎
- **背景**：本地开发与外部复现环境可能使用 DeepSeek 官方 API、OpenAI、第三方兼容中转站，或处于无 API Key 的演示状态。
- **决策**：
  1. 使用标准 `httpx` / OpenAI 兼容协议封装统一 LLM 客户端，仅需配置 `LLM_BASE_URL`、`LLM_API_KEY`、`LLM_MODEL` 即可切换服务商。
  2. 支持原生 Tool Calling，并在服务商不支持或返回格式异常时自动降级为结构化 JSON 路由解析。
  3. 引入 `LLM_MODE=auto|real|mock`：`auto` 模式下无 Key 时自动切换为确定性本地规划器，但所有数据查询、异常判定、补发落库与日志写入均为**真实数据库执行**，并在 UI 中明确提示当前引擎模式。
- **收益**：保证任意开发者克隆项目后 1 分钟内即可跑通完整业务闭环，接入 DeepSeek/中转站时又能展示真实大模型规划与回复能力。

## ADR-003：引入运行时业务 Skill + 前端设计 Skill 双资产体系
- **背景**：将业务 SOP 与 UI 规范硬编码在代码里难以维护，也不利于展示现代 AI 工程中的 Skill 编排能力。
- **决策**：在 `skills/` 目录维护结构化 `SKILL.md` 文件：
  - `order-exception-triage` 与 `reship-risk-control` 在运行时由 `SkillLoader` 读取，并作为系统策略上下文注入 Supervisor / After-sales Agent。
  - `orderpilot-ui-design` 与 `docs/design_system.md` 固化极简中文 AI 工作台设计规范。

## ADR-004：Human-in-the-Loop（人工审批）与防重复补发硬约束
- **背景**：电商售后补发直接涉及资金与库存损耗，不允许 AI 越权执行。
- **决策**：
  1. `After-sales Agent` 只能创建状态为 `pending` 的补发申请，无权修改 `orders.status` 或审批通过。
  2. 数据库层通过部分唯一索引（同一 `order_no` 仅允许存在一条 `pending` 或 `approved` 的有效补发单）+ Service 层事务校验双重阻止重复补发。
  3. 审批接口校验操作角色令牌（`X-Role` / `X-Auth-Token`），记录审批人、审批意见与时间戳。

## ADR-005：极简中文 AI 工作台前端架构
- **背景**：相比堆砌表格的传统后台，AI Native 运营工具更强调“自然语言驱动 + 多 Agent 协作过程可观测 + 关键节点人工确认”。
- **决策**：前端采用 `Next.js (App Router) + TypeScript + Tailwind CSS`，以浅色克制留白、清晰信息层级和极简中文界面呈现三大视图：AI 协作工作台、审批与订单中心、运营与效能看板。所有业务数据严格来自 FastAPI 真实接口。
