import time
import uuid
from typing import Any

from backend.app.llm.client import LLMReplyResult, UnifiedLLMClient
from backend.app.schemas.agent import AgentStepSummary, CreatedReshipSummary
from backend.app.services.log_service import LogService


class ResponseAgent:
    """严格基于上游业务工具真实返回结果组织中文最终答复与建议，严禁编造业务事实。"""

    agent_name = "ResponseAgent"

    def __init__(self, llm_client: UnifiedLLMClient, log_service: LogService) -> None:
        self.llm_client = llm_client
        self.log_service = log_service

    def synthesize(
        self,
        *,
        user_message: str,
        intent: str,
        facts: dict[str, Any],
        skill_context: str,
        created_reship: CreatedReshipSummary | None,
        session_id: str,
        parent_task_id: str,
    ) -> tuple[AgentStepSummary, LLMReplyResult]:
        task_id = f"task-{uuid.uuid4().hex[:12]}"
        t0 = time.perf_counter()
        self.log_service.create_task(
            task_id=task_id,
            parent_task_id=parent_task_id,
            session_id=session_id,
            agent_name=self.agent_name,
            task_type="response_synthesis",
            input_payload={"intent": intent, "has_reship": created_reship is not None},
        )

        fallback_reply, recommendations = self._build_deterministic_reply(intent, facts, created_reship)
        llm_res = self.llm_client.synthesize_reply(
            user_message=user_message,
            facts=facts,
            skill_context=skill_context,
            fallback_reply=fallback_reply,
            fallback_recommendations=recommendations,
        )

        elapsed = max(1, int((time.perf_counter() - t0) * 1000))
        self.log_service.record_tool_log(
            task_id=task_id,
            agent_name=self.agent_name,
            tool_name="synthesize_response",
            status="success",
            duration_ms=elapsed,
            input_data={"intent": intent, "engine_mode": llm_res.engine_mode},
            output_data={"reply_length": len(llm_res.reply), "recommendations_count": len(llm_res.recommendations)},
        )
        self.log_service.finish_task(
            task_id,
            status="completed",
            output_payload={"engine_mode": llm_res.engine_mode, "model_name": llm_res.model_name},
            duration_ms=elapsed,
        )
        step = AgentStepSummary(
            task_id=task_id,
            agent_name=self.agent_name,
            task_type="response_synthesis",
            tool_name="synthesize_response",
            status="completed",
            duration_ms=elapsed,
            summary="已根据真实核验结果整理出结论与下一步处理建议。",
            data={"engine_mode": llm_res.engine_mode, "model_name": llm_res.model_name},
        )
        return step, llm_res

    def _build_deterministic_reply(
        self,
        intent: str,
        facts: dict[str, Any],
        created_reship: CreatedReshipSummary | None,
    ) -> tuple[str, list[str]]:
        channel_cn = {"Tmall": "天猫", "JD": "京东", "Amazon": "亚马逊", "TikTok": "抖音海外", "Shopify": "独立站"}
        order_status_cn = {
            "paid": "已支付",
            "pending_shipment": "待发货",
            "shipped": "已发货",
            "delivered": "已签收",
            "cancelled": "已取消",
            "after_sales": "售后中",
        }
        log_status_cn = {
            "not_shipped": "未揽收",
            "in_transit": "运输中",
            "out_for_delivery": "派送中",
            "delivered": "已签收",
            "customs_hold": "清关滞留",
            "exception": "承运异常",
            "lost": "确认丢件",
        }
        exc_type_cn = {
            "unshipped_timeout": "未发货超时",
            "transit_stalled": "物流在途停滞",
            "customs_hold": "清关滞留",
            "carrier_exception": "承运商异常",
            "package_lost": "确认丢件",
        }
        risk_cn = {"high": "高风险", "medium": "中风险", "low": "低风险", "none": "正常"}

        if intent == "clarification_needed":
            return (
                "请提供具体订单编号（例如 ORD001），或直接询问「汇总当前所有异常订单」「查看待审批补发单」，我来为您核查处理。",
                ["尝试输入：我的订单 ORD001 三天没有发货了，帮我排查并申请补发", "尝试输入：汇总当前所有异常订单"],
            )

        if intent == "exception_overview":
            overview = facts.get("exception_overview") or {}
            total = overview.get("total_exceptions", 0)
            samples = overview.get("samples") or []
            lines = [f"当前共检测到 **{total} 笔需跟进的异常订单**，重点如下："]
            for s in samples[:8]:
                reship_tag = "（已有补发申请）" if s.get("has_active_reship") else "（待处理）"
                lines.append(
                    f"- **{s['order_no']}**（{channel_cn.get(s['channel'], s['channel'])}）| "
                    f"{exc_type_cn.get(s['exception_type'], s['exception_type'])} | "
                    f"{risk_cn.get(s['risk_level'], s['risk_level'])} | 金额 {s['total_amount']} {s['currency']} {reship_tag}"
                )
            return (
                "\n".join(lines),
                ["前往「审批与订单」筛选异常订单逐一跟进", "输入具体订单号（如 ORD001）发起单笔深度排查"],
            )

        if intent == "pending_approvals":
            pending = facts.get("pending_approvals") or {}
            total = pending.get("pending_total", 0)
            items = pending.get("items") or []
            if total == 0:
                return ("当前没有待审批的补发申请。", ["如需巡检履约风险，可输入「汇总所有异常订单」"])
            lines = [f"当前共有 **{total} 条待主管审批的补发申请**："]
            for item in items:
                lines.append(
                    f"- **{item['request_no']}** | 订单 {item['order_no']} | {risk_cn.get(item['risk_level'], item['risk_level'])} | 原因：{item['reason']}"
                )
            return (
                "\n".join(lines),
                ["请审批主管前往「审批与订单」核验并决定批准或驳回"],
            )

        order = facts.get("order")
        if not order:
            return (
                f"未查询到对应订单记录（{facts.get('order_no') or '未知单号'}），请核对订单编号是否正确。",
                ["请检查订单号格式（例如 ORD001）后重试"],
            )

        logistics_pack = facts.get("logistics") or {}
        logistics = logistics_pack.get("logistics") or order.get("logistics") or {}
        exc = logistics_pack.get("exception") or order.get("exception") or {}
        items_desc = "、".join(f"{it['product_name']}×{it['quantity']}" for it in order.get("items", []))

        lines = [
            f"### 订单 {order['order_no']} 核查结果",
            f"- **订单信息**：{channel_cn.get(order['channel'], order['channel'])} · {order_status_cn.get(order['status'], order['status'])} · 金额 **{order['total_amount']} {order['currency']}** · 商品：{items_desc}",
            f"- **物流动态**：承运商 {logistics.get('carrier', '未分配')} · {log_status_cn.get(logistics.get('status', ''), '未知')} · 最近节点：{logistics.get('last_location') or '暂无'}（{logistics.get('last_event') or '暂无更新'}）",
        ]
        recommendations: list[str] = []

        if exc.get("is_exception"):
            lines.append(
                f"- **异常判定**：【{exc.get('exception_label')}】（{risk_cn.get(exc.get('risk_level', ''), '中风险')}，停滞 {exc.get('stalled_hours')} 小时）——{exc.get('reason')}"
            )
            if exc.get("suggested_action"):
                recommendations.append(str(exc["suggested_action"]))
        else:
            lines.append(f"- **异常判定**：状态正常（{exc.get('reason', '未触发异常规则')}）。")
            recommendations.append("按常规履约时效持续跟进即可。")

        reship_outcome = facts.get("reship_outcome")
        if created_reship:
            lines.append(
                f"- **补发申请（待审批）**：已为您提交补发单 **{created_reship.request_no}**（{risk_cn.get(created_reship.risk_level, created_reship.risk_level)} · 待主管审批）。系统不会自动发货，请等待主管确认后出库。"
            )
            recommendations.insert(0, f"请审批主管前往「审批与订单」处理补发单 {created_reship.request_no}")
        elif reship_outcome and reship_outcome.get("blocked"):
            lines.append(f"- **补发风控提示**：{reship_outcome.get('message')}")
            recommendations.append("如需跟进历史补发单或人工特批，请前往「审批与订单」核查。")
        elif exc.get("is_exception"):
            recommendations.append(f"若确认需要补发，可直接回复「为 {order['order_no']} 申请补发」或在订单详情页提交。")

        return "\n".join(lines), recommendations
