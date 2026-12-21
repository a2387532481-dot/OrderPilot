import json

from fastapi.testclient import TestClient
import pytest

from backend.app.config import get_settings
from backend.app.llm.client import UnifiedLLMClient


def test_multi_agent_order_check_and_reship_proposal(client: TestClient) -> None:
    # 1. 自然语言查询 ORD001 并申请补发：应依次触发 Supervisor -> Order -> Logistics -> AfterSales -> Response
    resp = client.post(
        "/api/v1/assistant/chat",
        json={
            "message": "我的订单 ORD001 三天没有发货了，帮我排查异常并申请补发",
            "allow_reship_proposal": True,
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["engine_mode"] == "mock_fallback"
    assert body["intent"] == "order_exception_and_reship"
    assert "order-exception-triage" in body["applied_skills"]
    assert "reship-risk-control" in body["applied_skills"]

    agents = [step["agent_name"] for step in body["steps"]]
    assert agents == [
        "SupervisorAgent",
        "OrderAgent",
        "LogisticsAgent",
        "AfterSalesAgent",
        "ResponseAgent",
    ]
    assert body["created_reship_request"] is not None
    assert body["created_reship_request"]["order_no"] == "ORD001"
    assert body["created_reship_request"]["status"] == "pending"
    assert "ORD001" in body["reply"]

    # 2. 再次为 ORD001 申请补发，应被风控防重拦截而不生成第二条
    dup_resp = client.post(
        "/api/v1/assistant/chat",
        json={
            "message": "再帮我给 ORD001 申请一次补发",
            "session_id": body["session_id"],
            "allow_reship_proposal": True,
        },
    )
    assert dup_resp.status_code == 200
    dup_body = dup_resp.json()
    assert dup_body["created_reship_request"] is None
    after_sales_steps = [s for s in dup_body["steps"] if s["agent_name"] == "AfterSalesAgent"]
    assert len(after_sales_steps) == 1
    assert after_sales_steps[0]["status"] == "skipped"
    assert after_sales_steps[0]["data"]["error_code"] == "DUPLICATE_RESHIP_REQUEST"

    # 3. 确认订单核心状态未被 Agent 擅自篡改
    order_detail = client.get("/api/v1/orders/ORD001").json()
    assert order_detail["status"] == "pending_shipment"

    # 4. 确认任务树和工具调用日志已真实落库
    tasks_resp = client.get(f"/api/v1/agent-tasks?session_id={body['session_id']}").json()
    assert tasks_resp["total"] >= 5
    logs_resp = client.get("/api/v1/agent-logs?limit=20").json()
    assert logs_resp["total"] >= 5


def test_multi_agent_overview_and_pending_approvals(client: TestClient) -> None:
    overview = client.post(
        "/api/v1/assistant/chat",
        json={"message": "帮我汇总当前所有异常订单"},
    )
    assert overview.status_code == 200
    assert overview.json()["intent"] == "exception_overview"
    assert "异常订单" in overview.json()["reply"]

    pending = client.post(
        "/api/v1/assistant/chat",
        json={"message": "当前有哪些待审批的补发单？"},
    )
    assert pending.status_code == 200
    assert pending.json()["intent"] == "pending_approvals"
    assert "RSP-20261220-SEED0001" in pending.json()["reply"]


def test_sse_stream_endpoint_emits_start_steps_and_final(client: TestClient) -> None:
    with client.stream(
        "POST",
        "/api/v1/assistant/chat/stream",
        json={"message": "帮我查一下 ORD002 的物流停滞情况"},
    ) as resp:
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers["content-type"]
        raw = "".join(resp.iter_text())

    events = []
    for block in raw.strip().split("\n\n"):
        lines = block.strip().splitlines()
        ev_name = None
        ev_data = None
        for line in lines:
            if line.startswith("event: "):
                ev_name = line.removeprefix("event: ").strip()
            elif line.startswith("data: "):
                ev_data = json.loads(line.removeprefix("data: ").strip())
        if ev_name:
            events.append((ev_name, ev_data))

    event_names = [e[0] for e in events]
    assert event_names[0] == "start"
    assert event_names.count("step") == 4  # Supervisor + Order + Logistics + Response
    assert event_names[-1] == "final"
    assert events[-1][1]["intent"] == "logistics_exception"


def test_real_mode_without_api_key_returns_503(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_MODE", "real")
    monkeypatch.setenv("LLM_API_KEY", "")
    get_settings.cache_clear()

    resp = client.post("/api/v1/assistant/chat", json={"message": "查一下 ORD001"})
    assert resp.status_code == 503
    assert resp.json()["error"]["code"] == "LLM_UNAVAILABLE"

    stream_resp = client.post("/api/v1/assistant/chat/stream", json={"message": "查一下 ORD001"})
    assert stream_resp.status_code == 503
    assert stream_resp.json()["error"]["code"] == "LLM_UNAVAILABLE"
    get_settings.cache_clear()


def test_llm_client_tool_calling_and_json_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_MODE", "real")
    monkeypatch.setenv("LLM_API_KEY", "sk-test-dummy-value-only")
    monkeypatch.setenv("LLM_BASE_URL", "https://api.deepseek.com/v1")
    monkeypatch.setenv("LLM_MODEL", "deepseek-chat")
    get_settings.cache_clear()

    client_obj = UnifiedLLMClient(get_settings())
    calls = {"count": 0}

    def fake_post(payload):
        calls["count"] += 1
        # 模拟第一次原生 Tool Calling 失败，第二次 JSON 降级成功
        if "tools" in payload:
            raise RuntimeError("relay_no_tools_support")
        return {
            "choices": [
                {
                    "message": {
                        "content": '{"intent":"order_exception_and_reship","order_no":"ORD004","needs_order_lookup":true,"needs_logistics_check":true,"needs_reship_proposal":true,"reship_reason":"丢件申请补发"}'
                    }
                }
            ]
        }

    monkeypatch.setattr(client_obj, "_post_chat_completions", fake_post)
    decision = client_obj.plan_routing("ORD004 丢件了请帮我申请补发", skill_context="SOP", allow_reship_proposal=True)
    assert calls["count"] == 2
    assert decision.engine_mode == "real_llm"
    assert decision.model_name == "deepseek-chat"
    assert decision.order_no == "ORD004"
    assert decision.needs_reship_proposal is True
    assert decision.used_tool_calling is False
    assert decision.fallback_reason is not None
    get_settings.cache_clear()
