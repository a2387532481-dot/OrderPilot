"""
OrderPilot 仿真电商多渠道数据初始化脚本（幂等）。
覆盖 32 笔多渠道模拟订单（Amazon / Shopify / TikTok / Tmall / JD），
完整包含 5 类业务异常、正常履约、已签收、已取消、预置审批流与 Agent 历史日志。
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.database.init_db import init_db
from backend.app.database.models import (
    AgentLog,
    AgentTask,
    Logistics,
    Order,
    OrderItem,
    ReshipRequest,
)
from backend.app.database.session import get_session_factory


def build_seed_orders(now: datetime) -> list[dict]:
    """构建 32 笔通用消费电子/办公家居电商模拟订单，绝不绑定真实生产数据。"""
    catalog = [
        ("SKU-KB-75PRO", "75% 无线三模机械键盘", Decimal("429.00")),
        ("SKU-HP-ANC02", "主动降噪头戴式蓝牙耳机", Decimal("699.00")),
        ("SKU-MN-156HD", "15.6 英寸便携 IPS 显示器", Decimal("1199.00")),
        ("SKU-MS-ERGO3", "双模人体工学静音鼠标", Decimal("189.00")),
        ("SKU-LP-DESK1", "全光谱护眼智能桌面台灯", Decimal("259.00")),
        ("SKU-ST-ALUM8", "铝合金多角度笔记本支架", Decimal("149.00")),
        ("SKU-SP-MINI4", "便携防尘防水蓝牙音箱", Decimal("299.00")),
        ("SKU-WC-4KPRO", "4K 自动对焦办公摄像头", Decimal("549.00")),
        ("SKU-DK-TB09", "多功能桌面扩展底座", Decimal("369.00")),
        ("SKU-MG-PAD05", "超纤防滑桌垫套装", Decimal("89.00")),
    ]

    # (order_no, channel, currency, region, order_status, created_ago_h, log_status, carrier, log_ago_h, location, event, item_indices)
    specs = [
        # --- 核心演示与 5 类异常覆盖 ---
        ("ORD001", "Tmall", "CNY", "上海", "pending_shipment", 78, "not_shipped", "SF Express", 78, "华东一号仓", "仓库已接单，等待拣货出库", [(0, 1), (3, 1)]),
        ("ORD002", "Amazon", "USD", "US-CA", "shipped", 150, "in_transit", "DHL", 96, "洛杉矶转运中心", "到达转运中心后暂无后续扫描", [(2, 1)]),
        ("ORD003", "Shopify", "USD", "UK-LDN", "shipped", 140, "customs_hold", "UPS", 84, "伦敦希思罗清关口岸", "等待补充商业发票申报核验", [(2, 1), (7, 1)]),
        ("ORD004", "TikTok", "USD", "US-TX", "shipped", 168, "lost", "UPS", 40, "达拉斯分拨中心", "承运商确认包裹分拣环节遗失", [(1, 1)]),
        ("ORD005", "JD", "CNY", "北京", "shipped", 88, "exception", "JD Logistics", 36, "北京朝阳营业部", "外包装轻微破损，待收件人确认签收方式", [(4, 1), (5, 1)]),
        ("ORD006", "Tmall", "CNY", "深圳", "pending_shipment", 112, "not_shipped", "SF Express", 112, "华南智能仓", "拣货队列积压，尚未交接快递", [(1, 1), (8, 1)]),
        ("ORD007", "Amazon", "USD", "US-NY", "shipped", 172, "in_transit", "DHL", 108, "纽约肯尼迪枢纽", "在途停滞超 4 天未见派送扫描", [(7, 1)]),
        ("ORD008", "Shopify", "USD", "DE-BER", "shipped", 98, "exception", "DHL", 28, "柏林派送站", "收件地址门牌号不完整，派送失败", [(0, 1)]),
        ("ORD009", "TikTok", "USD", "US-FL", "pending_shipment", 62, "not_shipped", "Yanwen", 62, "深圳跨境仓", "等待国际面单回传", [(6, 2)]),
        ("ORD010", "Amazon", "USD", "JP-TYO", "shipped", 130, "customs_hold", "DHL", 76, "东京成田海关", "海关随机查验中", [(1, 2)]),
        ("ORD011", "JD", "CNY", "广州", "shipped", 124, "in_transit", "JD Logistics", 82, "武汉中转场", "干线车辆调度延误，轨迹暂停更新", [(2, 1)]),
        ("ORD012", "Tmall", "CNY", "杭州", "shipped", 132, "lost", "SF Express", 18, "杭州萧山集散点", "站内复核确认件已遗失", [(3, 1), (9, 1)]),
        ("ORD013", "Shopify", "USD", "CA-TOR", "pending_shipment", 54, "not_shipped", "UPS", 54, "宁波保税仓", "订单已审核，待装车发运", [(8, 1), (5, 1)]),
        ("ORD014", "TikTok", "USD", "UK-MAN", "shipped", 110, "exception", "Yanwen", 30, "曼彻斯特派送点", "收件人不在家且无法联系", [(4, 1)]),
        # --- 正常履约、已签收、刚下单与已取消订单 ---
        ("ORD015", "Tmall", "CNY", "成都", "shipped", 36, "in_transit", "SF Express", 8, "重庆分拨中心", "已发往成都双流集散中心", [(0, 1)]),
        ("ORD016", "JD", "CNY", "南京", "delivered", 72, "delivered", "JD Logistics", 12, "南京鼓楼区", "本人已签收", [(1, 1)]),
        ("ORD017", "Amazon", "USD", "US-WA", "delivered", 120, "delivered", "UPS", 20, "西雅图", "已投递至前门签收", [(7, 1), (3, 1)]),
        ("ORD018", "Shopify", "USD", "AU-SYD", "shipped", 48, "out_for_delivery", "DHL", 4, "悉尼市中心", "派送员正在派件", [(6, 1)]),
        ("ORD019", "TikTok", "USD", "US-IL", "paid", 12, "not_shipped", "Yanwen", 12, "华南跨境仓", "已支付，排队配货中（未超期）", [(5, 1), (9, 1)]),
        ("ORD020", "Tmall", "CNY", "苏州", "pending_shipment", 20, "not_shipped", "SF Express", 20, "华东一号仓", "正常打单拣货中", [(4, 1)]),
        ("ORD021", "JD", "CNY", "武汉", "delivered", 96, "delivered", "JD Logistics", 24, "武汉光谷", "已存入智能快递柜并取件", [(8, 1)]),
        ("ORD022", "Amazon", "USD", "DE-MUC", "shipped", 60, "in_transit", "DHL", 14, "法兰克福枢纽", "清关完成，转运中", [(0, 1), (3, 1)]),
        ("ORD023", "Shopify", "USD", "FR-PAR", "cancelled", 80, "not_shipped", "UPS", 80, "华东仓", "客户主动取消订单并已退款", [(1, 1)]),
        ("ORD024", "Tmall", "CNY", "厦门", "delivered", 84, "delivered", "SF Express", 16, "厦门思明区", "前台代签收", [(6, 1), (9, 1)]),
        ("ORD025", "JD", "CNY", "西安", "shipped", 30, "out_for_delivery", "JD Logistics", 3, "西安高新区", "快递员派送中", [(7, 1)]),
        ("ORD026", "TikTok", "USD", "US-CA", "delivered", 144, "delivered", "UPS", 32, "旧金山", "已签收", [(3, 2)]),
        ("ORD027", "Amazon", "USD", "UK-LDN", "paid", 18, "not_shipped", "DHL", 18, "华南跨境仓", "等待库内复核（正常时效内）", [(2, 1)]),
        ("ORD028", "Shopify", "USD", "SG-SIN", "delivered", 108, "delivered", "DHL", 18, "新加坡", "收件人已签收", [(4, 1), (8, 1)]),
        ("ORD029", "Tmall", "CNY", "长沙", "cancelled", 50, "not_shipped", "SF Express", 50, "华中仓", "支付超时取消", [(5, 1)]),
        ("ORD030", "JD", "CNY", "郑州", "shipped", 42, "in_transit", "JD Logistics", 10, "郑州分拣中心", "正常转运中", [(0, 1), (9, 1)]),
        ("ORD031", "Amazon", "USD", "US-NY", "delivered", 160, "delivered", "UPS", 48, "布鲁克林", "已签收", [(6, 1)]),
        ("ORD032", "TikTok", "USD", "US-WA", "shipped", 52, "in_transit", "Yanwen", 16, "西雅图口岸", "完成入境扫描，转本地派送", [(1, 1)]),
    ]

    customer_names = [
        "林安", "周叙", "陈明远", "赵知微", "吴清扬", "孙嘉禾", "郑思齐", "王景行",
        "李书言", "张墨白", "何念初", "高远航", "许闻声", "梁致远", "宋清欢", "沈砚秋",
    ]

    orders_data = []
    for idx, spec in enumerate(specs, start=1):
        (
            order_no,
            channel,
            currency,
            region,
            order_status,
            created_ago_h,
            log_status,
            carrier,
            log_ago_h,
            location,
            event,
            item_indices,
        ) = spec
        items = []
        total = Decimal("0.00")
        for cat_idx, qty in item_indices:
            sku, name, base_price = catalog[cat_idx]
            unit_price = (base_price / Decimal("7.0")).quantize(Decimal("0.01")) if currency == "USD" else base_price
            items.append(
                {
                    "sku": sku,
                    "product_name": name,
                    "quantity": qty,
                    "unit_price": unit_price,
                }
            )
            total += unit_price * qty

        created_at = now - timedelta(hours=created_ago_h)
        updated_at = now - timedelta(hours=min(created_ago_h, log_ago_h))
        tracking_no = None if log_status == "not_shipped" else f"TRK{now.strftime('%y%m')}{idx:05d}OP"

        orders_data.append(
            {
                "order_no": order_no,
                "customer_id": f"CUST-{1000 + idx}",
                "customer_name": customer_names[(idx - 1) % len(customer_names)],
                "channel": channel,
                "total_amount": total,
                "currency": currency,
                "status": order_status,
                "shipping_region": region,
                "created_at": created_at,
                "updated_at": updated_at,
                "items": items,
                "logistics": {
                    "tracking_no": tracking_no,
                    "carrier": carrier,
                    "status": log_status,
                    "last_location": location,
                    "last_event": event,
                    "last_updated_at": now - timedelta(hours=log_ago_h),
                },
            }
        )
    return orders_data


def seed_database(db: Session) -> dict[str, int]:
    """幂等初始化模拟数据；已存在订单则跳过插入。"""
    now = datetime.now(timezone.utc)
    existing_count = len(db.execute(select(Order.id)).scalars().all())
    if existing_count >= 30:
        return {"orders_inserted": 0, "reships_inserted": 0, "logs_inserted": 0}

    orders_data = build_seed_orders(now)
    orders_inserted = 0
    for data in orders_data:
        exists = db.execute(select(Order).where(Order.order_no == data["order_no"])).scalar_one_or_none()
        if exists:
            continue
        order = Order(
            order_no=data["order_no"],
            customer_id=data["customer_id"],
            customer_name=data["customer_name"],
            channel=data["channel"],
            total_amount=data["total_amount"],
            currency=data["currency"],
            status=data["status"],
            shipping_region=data["shipping_region"],
            created_at=data["created_at"],
            updated_at=data["updated_at"],
        )
        for item in data["items"]:
            order.items.append(OrderItem(**item))
        order.logistics = Logistics(**data["logistics"])
        db.add(order)
        orders_inserted += 1

    db.commit()

    # 预置 3 条覆盖 pending / approved / rejected 的补发审批记录
    seed_reships = [
        ReshipRequest(
            request_no="RSP-20261220-SEED0001",
            order_no="ORD006",
            reason="订单下单超 110 小时仍未完成出库，客户催单要求优先补发。",
            risk_level="high",
            requested_by="after_sales_agent",
            status="pending",
            created_at=now - timedelta(hours=10),
        ),
        ReshipRequest(
            request_no="RSP-20261219-SEED0002",
            order_no="ORD007",
            reason="DHL 在途停滞超 108 小时，核实包裹异常滞留，申请补发。",
            risk_level="medium",
            requested_by="op_lin",
            status="approved",
            approver="mgr_chen",
            approval_comment="核实枢纽滞留属实，已批准优先补发并跟进原件拦截。",
            approved_at=now - timedelta(hours=18),
            created_at=now - timedelta(hours=24),
        ),
        ReshipRequest(
            request_no="RSP-20261218-SEED0003",
            order_no="ORD008",
            reason="首次派送因地址不完整失败，申请重新补发。",
            risk_level="medium",
            requested_by="op_zhou",
            status="rejected",
            approver="mgr_chen",
            approval_comment="包裹仍在当地派送站，请先联系客户补全门牌号安排二次派送，暂不补发。",
            approved_at=now - timedelta(hours=20),
            created_at=now - timedelta(hours=26),
        ),
    ]
    reships_inserted = 0
    for req in seed_reships:
        exists = db.execute(
            select(ReshipRequest).where(ReshipRequest.request_no == req.request_no)
        ).scalar_one_or_none()
        if not exists:
            db.add(req)
            reships_inserted += 1
    db.commit()

    # 预置少量历史多 Agent 任务与工具调用日志（保障看板首屏真实可观测）
    seed_tasks = [
        AgentTask(
            task_id="seed-task-root-001",
            parent_task_id=None,
            session_id="seed-session-001",
            agent_name="SupervisorAgent",
            task_type="orchestrate",
            input_payload='{"message": "请排查 ORD006 为什么一直没有发货并评估补发"}',
            output_payload='{"intent": "order_exception_and_reship", "steps": 4}',
            status="completed",
            duration_ms=86,
            created_at=now - timedelta(hours=10, minutes=2),
            completed_at=now - timedelta(hours=10, minutes=1),
        ),
        AgentTask(
            task_id="seed-task-order-001",
            parent_task_id="seed-task-root-001",
            session_id="seed-session-001",
            agent_name="OrderAgent",
            task_type="order_lookup",
            input_payload='{"order_no": "ORD006"}',
            output_payload='{"order_no": "ORD006", "status": "pending_shipment"}',
            status="completed",
            duration_ms=14,
            created_at=now - timedelta(hours=10, minutes=2),
            completed_at=now - timedelta(hours=10, minutes=2),
        ),
        AgentTask(
            task_id="seed-task-log-001",
            parent_task_id="seed-task-root-001",
            session_id="seed-session-001",
            agent_name="LogisticsAgent",
            task_type="logistics_check",
            input_payload='{"order_no": "ORD006"}',
            output_payload='{"is_exception": true, "exception_type": "unshipped_timeout"}',
            status="completed",
            duration_ms=19,
            created_at=now - timedelta(hours=10, minutes=2),
            completed_at=now - timedelta(hours=10, minutes=2),
        ),
    ]
    for task in seed_tasks:
        if not db.get(AgentTask, task.task_id):
            db.add(task)
    db.commit()

    existing_logs = len(db.execute(select(AgentLog.id)).scalars().all())
    logs_inserted = 0
    if existing_logs == 0:
        seed_logs = [
            AgentLog(
                task_id="seed-task-order-001",
                agent_name="OrderAgent",
                tool_name="query_order",
                status="success",
                duration_ms=14,
                input_summary='{"order_no": "ORD006"}',
                output_summary='{"order_no": "ORD006", "channel": "Tmall", "status": "pending_shipment"}',
                created_at=now - timedelta(hours=10, minutes=2),
            ),
            AgentLog(
                task_id="seed-task-log-001",
                agent_name="LogisticsAgent",
                tool_name="check_order_exception",
                status="success",
                duration_ms=19,
                input_summary='{"order_no": "ORD006"}',
                output_summary='{"exception_type": "unshipped_timeout", "risk_level": "high"}',
                created_at=now - timedelta(hours=10, minutes=2),
            ),
            AgentLog(
                task_id="seed-task-root-001",
                agent_name="AfterSalesAgent",
                tool_name="create_reship_request",
                status="success",
                duration_ms=22,
                input_summary='{"order_no": "ORD006"}',
                output_summary='{"request_no": "RSP-20261220-SEED0001", "status": "pending"}',
                created_at=now - timedelta(hours=10, minutes=1),
            ),
        ]
        db.add_all(seed_logs)
        db.commit()
        logs_inserted = len(seed_logs)

    return {
        "orders_inserted": orders_inserted,
        "reships_inserted": reships_inserted,
        "logs_inserted": logs_inserted,
    }


def main() -> None:
    init_db()
    session_factory = get_session_factory()
    with session_factory() as db:
        summary = seed_database(db)
    print(f"OrderPilot seed completed: {summary}")


if __name__ == "__main__":
    main()
