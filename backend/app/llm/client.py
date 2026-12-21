from dataclasses import dataclass, field
import json
import re
from typing import Any, Literal

import httpx

from backend.app.config import Settings, get_settings
from backend.app.core.exceptions import AppException
from backend.app.core.security import redact_sensitive_data


ORDER_NO_PATTERN = re.compile(r"\bORD\d{3,8}\b", re.IGNORECASE)


@dataclass
class RoutingDecision:
    intent: Literal[
        "order_query",
        "logistics_exception",
        "order_exception_and_reship",
        "exception_overview",
        "pending_approvals",
        "clarification_needed",
    ]
    order_no: str | None = None
    needs_order_lookup: bool = False
    needs_logistics_check: bool = False
    needs_reship_proposal: bool = False
    reship_reason: str | None = None
    used_tool_calling: bool = False
    fallback_reason: str | None = None
    engine_mode: Literal["real_llm", "mock_fallback"] = "mock_fallback"
    model_name: str = "deterministic-planner"


@dataclass
class LLMReplyResult:
    reply: str
    recommendations: list[str] = field(default_factory=list)
    engine_mode: Literal["real_llm", "mock_fallback"] = "mock_fallback"
    model_name: str = "deterministic-planner"


def _extract_order_no(message: str) -> str | None:
    match = ORDER_NO_PATTERN.search(message)
    return match.group(0).upper() if match else None


def deterministic_route(message: str, allow_reship_proposal: bool = True) -> RoutingDecision:
    """无 API Key 或降级时的确定性意图路由（所有下游数据查询与落库仍为真实数据库执行）。"""
    text = message.strip()
    lower = text.lower()
    order_no = _extract_order_no(text)

    wants_reship = any(kw in lower for kw in ("补发", "重发", "reship", "售后申请", "申请补"))
    wants_logistics = any(
        kw in lower for kw in ("物流", "发货", "没发", "未发", "停滞", "卡住", "丢件", "清关", "异常", "快递", "到哪")
    )
    wants_approvals = any(kw in lower for kw in ("审批", "待办", "补发单", "补发申请"))
    wants_overview = any(kw in lower for kw in ("所有异常", "异常订单", "汇总", "巡检", "哪些订单", "全部异常"))

    if not order_no:
        if wants_approvals and not wants_overview:
            return RoutingDecision(
                intent="pending_approvals",
                order_no=None,
                needs_reship_proposal=False,
                engine_mode="mock_fallback",
                model_name="deterministic-planner",
            )
        if wants_overview or wants_logistics:
            return RoutingDecision(
                intent="exception_overview",
                order_no=None,
                needs_order_lookup=True,
                engine_mode="mock_fallback",
                model_name="deterministic-planner",
            )
        return RoutingDecision(
            intent="clarification_needed",
            order_no=None,
            engine_mode="mock_fallback",
            model_name="deterministic-planner",
        )

    if wants_reship and allow_reship_proposal:
        return RoutingDecision(
            intent="order_exception_and_reship",
            order_no=order_no,
            needs_order_lookup=True,
            needs_logistics_check=True,
            needs_reship_proposal=True,
            reship_reason=f"用户反馈：{text[:180]}",
            engine_mode="mock_fallback",
            model_name="deterministic-planner",
        )

    if wants_logistics:
        return RoutingDecision(
            intent="logistics_exception",
            order_no=order_no,
            needs_order_lookup=True,
            needs_logistics_check=True,
            needs_reship_proposal=False,
            engine_mode="mock_fallback",
            model_name="deterministic-planner",
        )

    return RoutingDecision(
        intent="order_query",
        order_no=order_no,
        needs_order_lookup=True,
        needs_logistics_check=True,
        needs_reship_proposal=False,
        engine_mode="mock_fallback",
        model_name="deterministic-planner",
    )


class UnifiedLLMClient:
    """
    兼容 OpenAI Chat Completions 协议的统一 LLM 客户端。
    支持 DeepSeek 官方 API、OpenAI 及各类兼容中转站；
    自动探测 Tool Calling 能力并在必要时降级为 JSON 规划或本地确定性规划。
    """

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def _endpoint(self) -> str:
        return self.settings.llm_base_url.rstrip("/") + "/chat/completions"

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.settings.llm_api_key.strip()}",
            "Content-Type": "application/json",
        }

    def _post_chat_completions(self, payload: dict[str, Any]) -> dict[str, Any]:
        last_err: Exception | None = None
        attempts = max(1, self.settings.llm_max_retries + 1)
        for _ in range(attempts):
            try:
                with httpx.Client(timeout=self.settings.llm_timeout_seconds) as client:
                    resp = client.post(self._endpoint(), headers=self._headers(), json=payload)
                if resp.status_code >= 400:
                    http_err = httpx.HTTPStatusError(
                        f"LLM API returned HTTP {resp.status_code}",
                        request=resp.request,
                        response=resp,
                    )
                    # 4xx（除 429 限流外）属于客户端/鉴权/参数错误，不进行无效重试
                    if 400 <= resp.status_code < 500 and resp.status_code != 429:
                        raise http_err
                    last_err = http_err
                    continue
                return resp.json()
            except httpx.HTTPStatusError as err:
                if 400 <= err.response.status_code < 500 and err.response.status_code != 429:
                    raise
                last_err = err
            except Exception as err:  # noqa: BLE001
                last_err = err
        assert last_err is not None
        raise last_err

    def _ensure_runtime_allowed(self) -> tuple[Literal["real_llm", "mock_fallback"], str]:
        if self.settings.llm_mode == "real" and not self.settings.has_llm_api_key:
            raise AppException(
                code="LLM_UNAVAILABLE",
                message="当前配置为 LLM_MODE=real，但未检测到 LLM_API_KEY，请在本地 .env 中配置后重试。",
                status_code=503,
            )
        return self.settings.resolve_llm_runtime()

    def plan_routing(
        self,
        message: str,
        skill_context: str,
        allow_reship_proposal: bool = True,
    ) -> RoutingDecision:
        engine_mode, model_name = self._ensure_runtime_allowed()
        if engine_mode == "mock_fallback":
            return deterministic_route(message, allow_reship_proposal=allow_reship_proposal)

        routing_tool = [
            {
                "type": "function",
                "function": {
                    "name": "select_execution_plan",
                    "description": "识别电商订单自动化任务意图并输出结构化 Agent 调度计划。",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "intent": {
                                "type": "string",
                                "enum": [
                                    "order_query",
                                    "logistics_exception",
                                    "order_exception_and_reship",
                                    "exception_overview",
                                    "pending_approvals",
                                    "clarification_needed",
                                ],
                            },
                            "order_no": {"type": ["string", "null"]},
                            "needs_order_lookup": {"type": "boolean"},
                            "needs_logistics_check": {"type": "boolean"},
                            "needs_reship_proposal": {"type": "boolean"},
                            "reship_reason": {"type": ["string", "null"]},
                        },
                        "required": [
                            "intent",
                            "needs_order_lookup",
                            "needs_logistics_check",
                            "needs_reship_proposal",
                        ],
                    },
                },
            }
        ]

        system_prompt = (
            "你是 OrderPilot 的 Supervisor 意图路由规划器。请严格根据用户输入规划需要调度的专业 Agent。\n"
            "约束：禁止编造不存在的订单号；仅当用户明确提出补发/重发/售后补发诉求且 allow_reship_proposal=true 时才将 needs_reship_proposal 设为 true。\n"
            f"allow_reship_proposal={str(allow_reship_proposal).lower()}\n"
            f"业务规则参考：\n{skill_context[:1800]}"
        )

        # 优先尝试原生 Tool Calling
        try:
            data = self._post_chat_completions(
                {
                    "model": model_name,
                    "temperature": 0,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": message},
                    ],
                    "tools": routing_tool,
                    "tool_choice": {"type": "function", "function": {"name": "select_execution_plan"}},
                }
            )
            msg_obj = data["choices"][0]["message"]
            tool_calls = msg_obj.get("tool_calls") or []
            if tool_calls:
                args = json.loads(tool_calls[0]["function"]["arguments"])
                return self._decision_from_dict(
                    args,
                    fallback_message=message,
                    allow_reship_proposal=allow_reship_proposal,
                    used_tool_calling=True,
                    model_name=model_name,
                )
        except Exception as tool_err:  # noqa: BLE001
            # 降级尝试纯 JSON 输出（兼容不支持原生 Tool Calling 的中转模型）
            try:
                json_prompt = (
                    system_prompt
                    + "\n请仅输出严格合法的 JSON 对象，包含字段：intent, order_no, needs_order_lookup, needs_logistics_check, needs_reship_proposal, reship_reason。"
                )
                data = self._post_chat_completions(
                    {
                        "model": model_name,
                        "temperature": 0,
                        "messages": [
                            {"role": "system", "content": json_prompt},
                            {"role": "user", "content": message},
                        ],
                    }
                )
                content = data["choices"][0]["message"].get("content", "")
                parsed = _extract_json_object(content)
                if parsed:
                    decision = self._decision_from_dict(
                        parsed,
                        fallback_message=message,
                        allow_reship_proposal=allow_reship_proposal,
                        used_tool_calling=False,
                        model_name=model_name,
                    )
                    decision.fallback_reason = f"tool_calling_fallback_to_json: {type(tool_err).__name__}"
                    return decision
            except Exception as json_err:  # noqa: BLE001
                if self.settings.llm_mode == "real":
                    raise AppException(
                        code="LLM_UNAVAILABLE",
                        message=f"真实 LLM 调用失败（{type(json_err).__name__}），请检查 LLM_BASE_URL、LLM_API_KEY 与模型名称。",
                        status_code=503,
                    ) from json_err
                fallback = deterministic_route(message, allow_reship_proposal=allow_reship_proposal)
                fallback.fallback_reason = f"auto_fallback_after_llm_error: {type(json_err).__name__}"
                return fallback

        fallback = deterministic_route(message, allow_reship_proposal=allow_reship_proposal)
        fallback.fallback_reason = "empty_llm_tool_response_fallback"
        return fallback

    def _decision_from_dict(
        self,
        raw: dict[str, Any],
        *,
        fallback_message: str,
        allow_reship_proposal: bool,
        used_tool_calling: bool,
        model_name: str,
    ) -> RoutingDecision:
        valid_intents = {
            "order_query",
            "logistics_exception",
            "order_exception_and_reship",
            "exception_overview",
            "pending_approvals",
            "clarification_needed",
        }
        intent = raw.get("intent") if raw.get("intent") in valid_intents else "order_query"
        order_no = raw.get("order_no") or _extract_order_no(fallback_message)
        if isinstance(order_no, str):
            order_no = order_no.strip().upper() or None
        needs_reship = bool(raw.get("needs_reship_proposal")) and allow_reship_proposal
        return RoutingDecision(
            intent=intent,  # type: ignore[arg-type]
            order_no=order_no,
            needs_order_lookup=bool(raw.get("needs_order_lookup", bool(order_no))),
            needs_logistics_check=bool(raw.get("needs_logistics_check", bool(order_no))),
            needs_reship_proposal=needs_reship,
            reship_reason=raw.get("reship_reason") or (f"用户反馈：{fallback_message[:180]}" if needs_reship else None),
            used_tool_calling=used_tool_calling,
            engine_mode="real_llm",
            model_name=model_name,
        )

    def synthesize_reply(
        self,
        *,
        user_message: str,
        facts: dict[str, Any],
        skill_context: str,
        fallback_reply: str,
        fallback_recommendations: list[str],
    ) -> LLMReplyResult:
        engine_mode, model_name = self._ensure_runtime_allowed()
        if engine_mode == "mock_fallback":
            return LLMReplyResult(
                reply=fallback_reply,
                recommendations=fallback_recommendations,
                engine_mode="mock_fallback",
                model_name="deterministic-planner",
            )

        # 外发给外部 LLM 前强制脱敏与最小化数据
        safe_facts = redact_sensitive_data(facts)
        system_prompt = (
            "你是 OrderPilot 的一线电商售后智能助手。请仅基于以下已脱敏的真实业务查询结果，用自然、简洁、通俗易懂的简体中文回复运营或客服同事。\n"
            "硬性约束：\n"
            "1. 严禁编造任何未出现在事实 JSON 中的订单号、金额、物流节点或审批结果。\n"
            "2. 面向业务人员表达，禁止在正文直接出现 pending_shipment、in_transit、lost、customs_hold、high、medium、pending 等英文程序枚举词或代码片段，请全部转换为自然中文（如“待发货”“运输中”“确认丢件”“清关滞留”“高风险”“待主管审批”）。\n"
            "3. 若已创建待审批补发单，必须明确提醒需由审批主管人工确认后才会安排出库，不得宣称已完成真实补发。\n"
            "4. 排版克制清晰，直接给出结论、关键事实与下一步建议。\n"
            f"参考业务规范：\n{skill_context[:1200]}"
        )
        try:
            data = self._post_chat_completions(
                {
                    "model": model_name,
                    "temperature": 0.2,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {
                            "role": "user",
                            "content": f"用户提问：{user_message}\n\n真实业务工具返回事实(JSON)：\n{json.dumps(safe_facts, ensure_ascii=False, default=str)}",
                        },
                    ],
                }
            )
            content = (data["choices"][0]["message"].get("content") or "").strip()
            if content:
                return LLMReplyResult(
                    reply=content,
                    recommendations=fallback_recommendations,
                    engine_mode="real_llm",
                    model_name=model_name,
                )
        except Exception as err:  # noqa: BLE001
            if self.settings.llm_mode == "real":
                raise AppException(
                    code="LLM_UNAVAILABLE",
                    message=f"真实 LLM 回复生成失败（{type(err).__name__}）。",
                    status_code=503,
                ) from err

        return LLMReplyResult(
            reply=fallback_reply,
            recommendations=fallback_recommendations,
            engine_mode="mock_fallback",
            model_name="deterministic-planner",
        )


def _extract_json_object(text: str) -> dict[str, Any] | None:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        parsed = json.loads(cleaned[start : end + 1])
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None
