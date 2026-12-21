# 外部平台接入指南（飞鸽客服 · 抖店开放平台 · 吉客云 ERP）

OrderPilot 已经在后端预留了标准接入骨架，并在「系统维护（`/maintenance`）」页面提供配置状态监测。后续对接真实企业系统时，无需改动前端工作台和 5 个 Agent 编排逻辑，只需按以下 3 步替换对应模块。

---

## 一、接入位点速查表

| 平台 | 代码骨架文件 | 环境变量（写入本地 `.env`） | 负责动作 |
| :--- | :--- | :--- | :--- |
| **抖店 · 飞鸽客服** | `backend/app/integrations/feige_client.py`<br>`backend/app/api/webhooks.py` | `FEIGE_APP_KEY`<br>`FEIGE_APP_SECRET`<br>`FEIGE_SHOP_ID`<br>`FEIGE_WEBHOOK_SECRET` | 接收买家催单 Webhook / 回传客服确认后的安抚答复 |
| **抖店开放平台** | `backend/app/integrations/douyin_shop_client.py` | `DOUYIN_APP_KEY`<br>`DOUYIN_APP_SECRET`<br>`DOUYIN_SHOP_ID` | 获取真实承诺发货截止时间（防延迟发货罚款）+ 实时核验无退款单（防退了款还补发） |
| **吉客云 ERP** | `backend/app/integrations/jackyun_erp_adapter.py`<br>`backend/app/services/erp_adapter.py` | `JACKYUN_BASE_URL`<br>`JACKYUN_APP_KEY`<br>`JACKYUN_APP_SECRET` | 查询全渠道真实订单、库存与发货轨迹；主管批准补发后幂等下推仓库出库 |

---

## 二、分步接入说明

### 1. 接入吉客云 ERP（最优先，作为真实数据主源）
1. 在吉客云开放平台申请自研应用，获取 `JACKYUN_APP_KEY` 和 `JACKYUN_APP_SECRET` 并填入 `.env`。
2. 补全 `backend/app/integrations/jackyun_erp_adapter.py` 中的：
   - `get_order_by_no()`：调用吉客云销售订单查询接口；
   - `get_logistics_by_order_no()`：调用吉客云发货单/物流轨迹查询接口；
   - `push_approved_reship()`：调用吉客云创建售后/补发单接口，**务必把 `request_no` 作为外部防重幂等单号传入**。
3. 在 `backend/app/services/order_service.py` 中将默认适配器切换为 `JackyunERPAdapter`，并在 `backend/app/services/reship_service.py` 的 `approve_request()` 审批通过时触发 `push_approved_reship()`。
4. **限流建议**：看板与全量异常巡检建议通过独立定时同步脚本每 5~10 分钟增量同步至本地 MySQL/PostgreSQL，单笔排查和审批放行时再实时回源吉客云。

### 2. 接入抖店开放平台（防超时赔付 + 防退款资损）
1. 在抖店开放平台完成店铺 OAuth 授权，配置 `DOUYIN_APP_KEY`、`DOUYIN_APP_SECRET`、`DOUYIN_SHOP_ID`（生产环境建议将 `access_token` 存入 Redis 定时自动刷新）。
2. 补全 `backend/app/integrations/douyin_shop_client.py` 中的 `get_order_guard_info()`：
   - 将返回的 `promised_ship_deadline` 接入 `evaluate_order_exception()`，在距离承诺发货截止不足 6 小时时自动升级为高风险预警；
   - 在 `reship_service.py` 的 `create_reship_request()` 与 `approve_request()` 前调用 `has_active_refund`，只要买家已发起退款立即熔断拦截。

### 3. 接入抖店「飞鸽」客服工作台
提供两种从轻到重的接入方式：
- **方式 A（最快落地 · 侧边栏辅助）**：将 OrderPilot 部署到内网 HTTPS 地址后，直接作为外部辅助页挂到客服浏览器侧边栏；客服粘贴单号查完结论后一键复制到飞鸽发出。
- **方式 B（全自动收发 · Webhook 接入）**：
  1. 在 `.env` 中配置 `FEIGE_*` 与 `FEIGE_WEBHOOK_SECRET`；
  2. 在抖店后台将飞鸽消息回调地址指向 `https://你的域名/api/v1/webhooks/feige`；
  3. 在 `backend/app/api/webhooks.py` 验签通过后调用现有 `SupervisorAgent(db).run(...)` 生成建议答复与待审批补发单，经客服确认后通过 `FeigeClient.send_reply_message()` 回传买家。

---

## 三、如何确认接入状态
配置完 `.env` 并重启后端后，进入左下角 **「系统维护」→「外部平台接口接入位点」**（或调用 `GET /api/v1/integrations/status`），对应平台徽标将自动从「待接入」变为「已配置密钥」（接口绝不返回任何明文密钥）。
