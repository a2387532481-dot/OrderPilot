---
name: order-exception-triage
description: 电商订单与物流异常分级诊断标准作业程序（SOP），供 Supervisor Agent 与 Logistics Agent 运行时加载。
---

# 订单与物流异常分级排查 SOP

## 1. 判定阈值（优先以环境变量为准）
- **未发货超时（`unshipped_timeout`）**：订单状态为 `paid` 或 `pending_shipment`，且距离下单时间超过 `UNSHIPPED_ALERT_HOURS`（默认 48 小时）。
- **物流在途停滞（`transit_stalled`）**：物流状态为 `in_transit`，且距离 `last_updated_at` 超过 `TRANSIT_STALL_ALERT_HOURS`（默认 72 小时）。
- **清关滞留（`customs_hold`）**：物流状态为 `customs_hold`。
- **明确异常/丢件（`carrier_exception` / `package_lost`）**：物流状态为 `exception` 或 `lost`。

## 2. 风险分级标准
- **高风险（`high`）**：`lost`（确认丢件）、未发货超时 >= 96 小时、或订单金额 >= 1000 且存在物流异常。
- **中风险（`medium`）**：未发货超时 48~96 小时、在途停滞 >= 72 小时、`customs_hold` 或 `exception`。
- **正常（`none`）**：未触发上述任意规则。

## 3. 输出约束
- 必须引用真实的订单号、物流状态、滞留小时数与最后更新时间。
- 禁止在未查询数据库/工具的情况下推测包裹位置或承诺发货时间。
