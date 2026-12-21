from collections.abc import Iterator
import time
import uuid
from typing import Any

from sqlalchemy.orm import Session

from backend.app.agents.after_sales_agent import AfterSalesAgent
from backend.app.agents.logistics_agent import LogisticsAgent
from backend.app.agents.order_agent import OrderAgent
from backend.app.agents.response_agent import ResponseAgent
from backend.app.config import Settings, get_settings
from backend.app.core.skill_loader import SkillLoader
from backend.app.llm.client import UnifiedLLMClient
from backend.app.schemas.agent import (
    AgentStepSummary,
    ChatRequest,
    ChatResponse,
    CreatedReshipSummary,
)
from backend.app.services.log_service import LogService


class SupervisorAgent:
    """
    OrderPilot 核心多 Agent 编排器：
    - 负责加载业务 Skill、识别意图、调度专业 Agent、强制最大步数保护（AGENT_MAX_STEPS）
    - 通过 run_stream() 实时产出每一步协作事件（start -> step* -> final），
      同时支持同步 REST 与实时 SSE 两种模式共享同一编排引擎。
    """

    agent_name = "SupervisorAgent"

    def __init__(
        self,
        db: Session,
        settings: Settings | None = None,
        llm_client: UnifiedLLMClient | None = None,
    ) -> None:
        self.db = db
        self.settings = settings or get_settings()
        self.skill_loader = SkillLoader(self.settings.skills_dir)
        self.log_service = LogService(db)
        self.llm_client = llm_client or UnifiedLLMClient(self.settings)

        self.order_agent = OrderAgent(db, self.settings, self.log_service)
        self.logistics_agent = LogisticsAgent(db, self.settings, self.log_service)
        self.after_sales_agent = AfterSalesAgent(db, self.settings, self.log_service)
        self.response_agent = ResponseAgent(self.llm_client, self.log_service)

    def run_stream(self, req: ChatRequest) -> Iterator[tuple[str, dict[str, Any]]]:
        t0 = time.perf_counter()
        session_id = (req.session_id or f"sess-{uuid.uuid4().hex[:12]}").strip()
        root_task_id = f"root-{uuid.uuid4().hex[:12]}"

        applied_skills = self.skill_loader.list_skill_names(business_only=True)
        skill_context = self.skill_loader.build_prompt_context(applied_skills)

        # 前置检查 LLM_MODE=real 无密钥情况（直接抛 503）
        decision = self.llm_client.plan_routing(
            message=req.message,
            skill_context=skill_context,
            allow_reship_proposal=req.allow_reship_proposal,
        )

        self.log_service.create_task(
            task_id=root_task_id,
            session_id=session_id,
            agent_name=self.agent_name,
            task_type="orchestrate",
            input_payload={
                "message": req.message,
                "allow_reship_proposal": req.allow_reship_proposal,
                "applied_skills": applied_skills,
            },
        )

        try:
            yield (
                "start",
                {
                    "session_id": session_id,
                    "root_task_id": root_task_id,
                    "engine_mode": decision.engine_mode,
                    "model_name": decision.model_name,
                    "intent": decision.intent,
                    "applied_skills": applied_skills,
                },
            )

            steps: list[AgentStepSummary] = []
            max_steps = max(1, self.settings.agent_max_steps)

            intent_cn = {
                "order_query": "查询订单详情",
                "logistics_exception": "排查物流与履约异常",
                "order_exception_and_reship": "排查异常并评估补发申请",
                "exception_overview": "全量异常订单巡检",
                "pending_approvals": "查询待审批补发单",
                "clarification_needed": "补充确认订单信息",
            }.get(decision.intent, decision.intent)

            # Step 1: Supervisor 规划记录
            plan_step = AgentStepSummary(
                task_id=root_task_id,
                agent_name=self.agent_name,
                task_type="route_plan",
                tool_name="plan_routing",
                status="completed",
                duration_ms=max(1, int((time.perf_counter() - t0) * 1000)),
                summary=(
                    f"已明确诉求：{intent_cn}"
                    + (f"（订单 {decision.order_no}）" if decision.order_no else "")
                    + "，开始分派对应环节核验。"
                ),
                data={
                    "intent": decision.intent,
                    "order_no": decision.order_no,
                    "used_tool_calling": decision.used_tool_calling,
                    "fallback_reason": decision.fallback_reason,
                },
            )
            steps.append(plan_step)
            yield ("step", plan_step.model_dump(mode="json"))

            facts: dict[str, Any] = {"order_no": decision.order_no}
            created_reship: CreatedReshipSummary | None = None

            def can_execute_more() -> bool:
                # 为 ResponseAgent 预留最后 1 步
                return len(steps) < max(2, max_steps - 1)

            if decision.intent == "exception_overview" and can_execute_more():
                step, overview = self.order_agent.list_exception_orders(
                    session_id=session_id,
                    parent_task_id=root_task_id,
                )
                steps.append(step)
                facts["exception_overview"] = overview
                yield ("step", step.model_dump(mode="json"))

            elif decision.intent == "pending_approvals" and can_execute_more():
                step, pending = self.after_sales_agent.list_pending_approvals(
                    session_id=session_id,
                    parent_task_id=root_task_id,
                )
                steps.append(step)
                facts["pending_approvals"] = pending
                yield ("step", step.model_dump(mode="json"))

            elif decision.order_no:
                order_found = False
                is_exception = False

                if decision.needs_order_lookup and can_execute_more():
                    order_step, order_data = self.order_agent.query_order(
                        order_no=decision.order_no,
                        session_id=session_id,
                        parent_task_id=root_task_id,
                    )
                    steps.append(order_step)
                    yield ("step", order_step.model_dump(mode="json"))
                    if order_data is not None:
                        order_found = True
                        facts["order"] = order_data
                        is_exception = bool((order_data.get("exception") or {}).get("is_exception"))

                if order_found and decision.needs_logistics_check and can_execute_more():
                    log_step, log_data = self.logistics_agent.inspect_logistics(
                        order_no=decision.order_no,
                        session_id=session_id,
                        parent_task_id=root_task_id,
                    )
                    steps.append(log_step)
                    yield ("step", log_step.model_dump(mode="json"))
                    if log_data is not None:
                        facts["logistics"] = log_data
                        is_exception = bool((log_data.get("exception") or {}).get("is_exception"))

                if order_found and decision.needs_reship_proposal and req.allow_reship_proposal and can_execute_more():
                    exc_reason = ((facts.get("logistics") or {}).get("exception") or {}).get("reason")
                    reship_reason = decision.reship_reason or exc_reason or f"订单 {decision.order_no} 异常触发补发申请"
                    if exc_reason and exc_reason not in reship_reason:
                        reship_reason = f"{reship_reason}（系统核验：{exc_reason}）"
                    reship_step, created_reship, outcome = self.after_sales_agent.propose_reship(
                        order_no=decision.order_no,
                        reason=reship_reason[:480],
                        is_exception=is_exception,
                        session_id=session_id,
                        parent_task_id=root_task_id,
                    )
                    steps.append(reship_step)
                    facts["reship_outcome"] = outcome
                    yield ("step", reship_step.model_dump(mode="json"))

            # 最后一步：ResponseAgent 汇总客观事实并生成中文答复
            resp_step, llm_reply = self.response_agent.synthesize(
                user_message=req.message,
                intent=decision.intent,
                facts=facts,
                skill_context=skill_context,
                created_reship=created_reship,
                session_id=session_id,
                parent_task_id=root_task_id,
            )
            steps.append(resp_step)
            yield ("step", resp_step.model_dump(mode="json"))

            total_elapsed = max(1, int((time.perf_counter() - t0) * 1000))
            final_response = ChatResponse(
                session_id=session_id,
                root_task_id=root_task_id,
                engine_mode=llm_reply.engine_mode,
                model_name=llm_reply.model_name,
                intent=decision.intent,
                applied_skills=applied_skills,
                reply=llm_reply.reply,
                steps=steps,
                created_reship_request=created_reship,
                recommendations=llm_reply.recommendations,
            )

            self.log_service.finish_task(
                root_task_id,
                status="completed",
                output_payload={
                    "intent": decision.intent,
                    "steps_count": len(steps),
                    "created_reship_no": created_reship.request_no if created_reship else None,
                },
                duration_ms=total_elapsed,
            )
            yield ("final", final_response.model_dump(mode="json"))
        except Exception as exc:
            # 异常兜底：防止根任务永久停留在 running 状态
            elapsed = max(1, int((time.perf_counter() - t0) * 1000))
            self.log_service.finish_task(
                root_task_id,
                status="failed",
                output_payload={"error": type(exc).__name__, "message": str(exc)[:300]},
                duration_ms=elapsed,
            )
            raise

    def run(self, req: ChatRequest) -> ChatResponse:
        final_payload: dict[str, Any] | None = None
        for event_name, payload in self.run_stream(req):
            if event_name == "final":
                final_payload = payload
        assert final_payload is not None
        return ChatResponse.model_validate(final_payload)
