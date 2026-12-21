# OrderPilot 数据库设计（Database Design）

使用 **SQLite + SQLAlchemy 2.x**，全部采用 ORM 与参数化查询，共 6 张核心表。

## 0. SQLite 工程与并发固化要求（必守）
- 每次建立数据库连接时必须通过 SQLAlchemy `connect` 事件执行：
  - `PRAGMA foreign_keys = ON;`（强制启用外键约束，防止孤儿记录）
  - `PRAGMA journal_mode = WAL;`（允许并发读写，避免 FastAPI 并发请求锁表）
  - `PRAGMA busy_timeout = 5000;`（5 秒忙等待，减少瞬时锁竞争错误）
- SQLAlchemy Engine 必须配置 `connect_args={"check_same_thread": False}`。
- 金额字段在应用层统一使用 Python `Decimal` 做计算与风险阈值比较，避免浮点精度误差。

## 1. ER 关系概览

```mermaid
erDiagram
    orders ||--o{ order_items : contains
    orders ||--o| logistics : tracks
    orders ||--o{ reship_requests : has
    agent_tasks ||--o{ agent_tasks : parent_of
    agent_tasks ||--o{ agent_logs : records
```

## 2. 表结构定义

### 2.1 `orders`（订单主表）
| 字段 | 类型 | 约束 | 说明 |
| :--- | :--- | :--- | :--- |
| `id` | INTEGER | PK, AI | 自增主键 |
| `order_no` | VARCHAR(32) | UNIQUE, NOT NULL, INDEX | 业务订单号，如 `ORD001` |
| `customer_id` | VARCHAR(64) | NOT NULL, INDEX | 脱敏客户标识，如 `CUST-1001` |
| `customer_name` | VARCHAR(64) | NOT NULL | 客户展示简称（模拟数据） |
| `channel` | VARCHAR(32) | NOT NULL, INDEX | 销售渠道：`Amazon` / `Shopify` / `TikTok` / `Tmall` / `JD` |
| `total_amount` | NUMERIC(10,2) | NOT NULL | 订单总金额 |
| `currency` | VARCHAR(8) | NOT NULL, DEFAULT `'CNY'` | 币种：`CNY` / `USD` |
| `status` | VARCHAR(32) | NOT NULL, INDEX | 订单状态：`paid` / `pending_shipment` / `shipped` / `delivered` / `cancelled` / `after_sales` |
| `shipping_region` | VARCHAR(64) | NOT NULL | 收货地区（如 `深圳` / `US-CA` / `UK-LDN`） |
| `created_at` | DATETIME | NOT NULL, INDEX | 下单时间（UTC） |
| `updated_at` | DATETIME | NOT NULL | 最后更新时间（UTC） |

### 2.2 `order_items`（订单商品明细表）
| 字段 | 类型 | 约束 | 说明 |
| :--- | :--- | :--- | :--- |
| `id` | INTEGER | PK, AI | 自增主键 |
| `order_no` | VARCHAR(32) | FK(`orders.order_no`), NOT NULL, INDEX | 关联订单号 |
| `sku` | VARCHAR(64) | NOT NULL | 商品 SKU |
| `product_name` | VARCHAR(128) | NOT NULL | 商品名称 |
| `quantity` | INTEGER | NOT NULL | 购买数量（>= 1） |
| `unit_price` | NUMERIC(10,2) | NOT NULL | 单价 |

### 2.3 `logistics`（物流轨迹与状态表）
| 字段 | 类型 | 约束 | 说明 |
| :--- | :--- | :--- | :--- |
| `id` | INTEGER | PK, AI | 自增主键 |
| `order_no` | VARCHAR(32) | FK(`orders.order_no`), UNIQUE, NOT NULL, INDEX | 关联订单号（1:1 主运单） |
| `tracking_no` | VARCHAR(64) | UNIQUE, NULLABLE | 物流单号（未发货时可为空） |
| `carrier` | VARCHAR(64) | NOT NULL | 承运商（如 `SF Express` / `DHL` / `UPS` / `Yanwen` / `JD Logistics`） |
| `status` | VARCHAR(32) | NOT NULL, INDEX | 物流状态：`not_shipped` / `in_transit` / `customs_hold` / `out_for_delivery` / `delivered` / `exception` / `lost` |
| `last_location` | VARCHAR(128) | NULLABLE | 最近节点位置 |
| `last_event` | VARCHAR(255) | NULLABLE | 最近物流事件描述 |
| `last_updated_at` | DATETIME | NOT NULL, INDEX | 物流最后更新时间（UTC） |

### 2.4 `reship_requests`（售后补发申请表）
| 字段 | 类型 | 约束 | 说明 |
| :--- | :--- | :--- | :--- |
| `id` | INTEGER | PK, AI | 自增主键 |
| `request_no` | VARCHAR(32) | UNIQUE, NOT NULL, INDEX | 申请单号，如 `RSP-20261221-001` |
| `order_no` | VARCHAR(32) | FK(`orders.order_no`), NOT NULL, INDEX | 关联订单号 |
| `reason` | TEXT | NOT NULL | 补发原因 |
| `risk_level` | VARCHAR(16) | NOT NULL, DEFAULT `'medium'` | 风险等级：`low` / `medium` / `high` |
| `requested_by` | VARCHAR(64) | NOT NULL | 发起方（如 `after_sales_agent` 或客服 ID） |
| `status` | VARCHAR(24) | NOT NULL, DEFAULT `'pending'`, INDEX | 审批状态：`pending` / `approved` / `rejected` |
| `approver` | VARCHAR(64) | NULLABLE | 审批人标识 |
| `approval_comment` | TEXT | NULLABLE | 审批备注 |
| `approved_at` | DATETIME | NULLABLE | 审批时间（UTC） |
| `created_at` | DATETIME | NOT NULL, INDEX | 创建时间（UTC） |

> **关键防重与并发约束**：
> 1. 在 SQLite 中建立部分唯一索引 `uq_active_reship_per_order ON reship_requests(order_no) WHERE status IN ('pending', 'approved')`，确保同一订单在存在待审批或已批准补发单时绝对无法重复创建；若历史申请被 `rejected`，允许重新发起。
> 2. Service 层除事务前置检查外，**必须捕获数据库 `IntegrityError` 并转换为 `409 Conflict`（错误码 `DUPLICATE_RESHIP_REQUEST`）**，避免并发提交产生 `500`。
> 3. `request_no` 严禁使用 `COUNT + 1` 生成，必须采用原子唯一格式 `RSP-{YYYYMMDD}-{8位大写随机十六进制}`（如 `RSP-20261221-A3F9C012`）配合唯一索引。

### 2.5 `agent_tasks`（Agent 任务编排记录表）
| 字段 | 类型 | 约束 | 说明 |
| :--- | :--- | :--- | :--- |
| `task_id` | VARCHAR(64) | PK | 任务唯一 ID（UUID） |
| `parent_task_id` | VARCHAR(64) | FK(`agent_tasks.task_id`), NULLABLE, INDEX | 父任务 ID（Supervisor 根任务为空） |
| `session_id` | VARCHAR(64) | NOT NULL, INDEX | 会话 ID |
| `agent_name` | VARCHAR(64) | NOT NULL, INDEX | 执行 Agent 名称 |
| `task_type` | VARCHAR(64) | NOT NULL | 任务类型（如 `orchestrate` / `order_lookup` / `logistics_check` / `reship_proposal` / `response_synthesis`） |
| `input_payload` | TEXT | NOT NULL | JSON 序列化输入（已脱敏） |
| `output_payload` | TEXT | NULLABLE | JSON 序列化结构化输出（已脱敏） |
| `status` | VARCHAR(24) | NOT NULL, INDEX | 状态：`running` / `completed` / `failed` / `skipped` |
| `duration_ms` | INTEGER | NULLABLE | 执行耗时（毫秒） |
| `created_at` | DATETIME | NOT NULL, INDEX | 开始时间 |
| `completed_at` | DATETIME | NULLABLE | 结束时间 |

### 2.6 `agent_logs`（Agent 工具调用与执行日志表）
| 字段 | 类型 | 约束 | 说明 |
| :--- | :--- | :--- | :--- |
| `id` | INTEGER | PK, AI | 自增主键 |
| `task_id` | VARCHAR(64) | FK(`agent_tasks.task_id`), NULLABLE, INDEX | 关联任务 ID |
| `agent_name` | VARCHAR(64) | NOT NULL, INDEX | Agent 名称或 `mcp_server` |
| `tool_name` | VARCHAR(64) | NOT NULL, INDEX | 调用的工具/服务名 |
| `status` | VARCHAR(24) | NOT NULL, INDEX | `success` / `failed` / `blocked` |
| `duration_ms` | INTEGER | NOT NULL | 耗时（毫秒） |
| `input_summary` | TEXT | NULLABLE | 脱敏入参摘要 |
| `output_summary` | TEXT | NULLABLE | 脱敏出参摘要 |
| `error_summary` | TEXT | NULLABLE | 错误摘要（严禁含密钥或敏感堆栈） |
| `created_at` | DATETIME | NOT NULL, INDEX | 记录时间 |
