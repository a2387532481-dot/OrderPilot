from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy.orm import Session

from backend.app.agents.supervisor import SupervisorAgent
from backend.app.config import get_settings
from backend.app.database.models import AgentTask, Logistics, Order, OrderItem
from backend.app.llm.client import UnifiedLLMClient
from backend.app.schemas.agent import ChatRequest
from tests.conftest import OPERATOR_HEADERS


def test_risk_level_consistency_between_exception_and_reship(
    client: TestClient,
    db_session: Session,
) -> None:
    """M1 回归：低金额但超 96 小时未发货的订单，异常诊断与补发单风险等级应统一为 high。"""
    now = datetime.now(timezone.utc)
    order = Order(
        order_no="ORD901",
        customer_id="CUST-9001",
        customer_name="测试用户",
        channel="Shopify",
        total_amount=Decimal("120.00"),
        currency="CNY",
        status="pending_shipment",
        shipping_region="上海",
        created_at=now - timedelta(hours=110),
        updated_at=now - timedelta(hours=110),
    )
    order.items.append(
        OrderItem(sku="SKU-TEST-1", product_name="便携配件", quantity=1, unit_price=Decimal("120.00"))
    )
    order.logistics = Logistics(
        order_no="ORD901",
        tracking_no=None,
        carrier="SF Express",
        status="not_shipped",
        last_location="上海仓",
        last_event="未出库",
        last_updated_at=now - timedelta(hours=110),
    )
    db_session.add(order)
    db_session.commit()

    exc = client.get("/api/v1/orders/ORD901/exception").json()
    assert exc["is_exception"] is True
    assert exc["risk_level"] == "high"

    reship = client.post(
        "/api/v1/reship-requests",
        headers=OPERATOR_HEADERS,
        json={"order_no": "ORD901", "reason": "超 110 小时未发货申请补发"},
    )
    assert reship.status_code == 201
    assert reship.json()["risk_level"] == exc["risk_level"] == "high"


def test_all_timestamps_serialize_with_utc_timezone(client: TestClient) -> None:
    """M2 回归：补发单、任务与执行日志 API 返回时间均携带 UTC 时区。"""
    reships = client.get("/api/v1/reship-requests").json()["items"]
    assert reships
    for item in reships:
        assert item["created_at"].endswith("Z") or item["created_at"].endswith("+00:00")
        if item["approved_at"]:
            assert item["approved_at"].endswith("Z") or item["approved_at"].endswith("+00:00")

    tasks = client.get("/api/v1/agent-tasks").json()["items"]
    assert tasks
    for t in tasks:
        assert t["created_at"].endswith("Z") or t["created_at"].endswith("+00:00")

    logs = client.get("/api/v1/agent-logs").json()["items"]
    assert logs
    for lg in logs:
        assert lg["created_at"].endswith("Z") or lg["created_at"].endswith("+00:00")


def test_supervisor_stream_marks_root_task_failed_on_error(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """M3 回归：编排中途抛出异常时，根任务必须落库为 failed 而非永久残留 running。"""
    supervisor = SupervisorAgent(db_session, settings=get_settings())

    def boom(**_kwargs):
        raise RuntimeError("simulated_midstream_failure")

    monkeypatch.setattr(supervisor.order_agent, "query_order", boom)

    stream = supervisor.run_stream(ChatRequest(message="查一下 ORD001 的状态"))
    start_event, start_payload = next(stream)
    assert start_event == "start"
    root_task_id = start_payload["root_task_id"]

    with pytest.raises(RuntimeError, match="simulated_midstream_failure"):
        for _ in stream:
            pass

    db_session.expire_all()
    root_task = db_session.get(AgentTask, root_task_id)
    assert root_task is not None
    assert root_task.status == "failed"
    assert root_task.completed_at is not None


def test_llm_client_does_not_retry_on_401(monkeypatch: pytest.MonkeyPatch) -> None:
    """低危 6 回归：遇到 HTTP 401 客户端鉴权错误时直接失败，不做无效重试。"""
    monkeypatch.setenv("LLM_MODE", "real")
    monkeypatch.setenv("LLM_API_KEY", "sk-invalid-key-for-test")
    monkeypatch.setenv("LLM_MAX_RETRIES", "3")
    get_settings.cache_clear()

    llm = UnifiedLLMClient(get_settings())
    call_count = {"n": 0}

    class FakeClient:
        def __init__(self, **_kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def post(self, url, headers=None, json=None):
            call_count["n"] += 1
            req = httpx.Request("POST", url)
            return httpx.Response(status_code=401, request=req, json={"error": "unauthorized"})

    monkeypatch.setattr(httpx, "Client", FakeClient)

    with pytest.raises(httpx.HTTPStatusError):
        llm._post_chat_completions({"model": "deepseek-chat", "messages": []})

    assert call_count["n"] == 1
    get_settings.cache_clear()


def test_integrations_status_and_feige_webhook_guard(client: TestClient) -> None:
    """外部平台接入状态接口不泄露密钥，且未配置飞鸽密钥时 Webhook 返回 503。"""
    resp = client.get("/api/v1/integrations/status")
    assert resp.status_code == 200
    items = resp.json()["items"]
    keys = {it["key"] for it in items}
    assert keys == {"feige", "douyin_shop", "jackyun_erp"}
    assert all(it["configured"] is False for it in items)

    hook = client.post("/api/v1/webhooks/feige", json={"content": "查一下订单"})
    assert hook.status_code == 503
    assert hook.json()["error"]["code"] == "INTEGRATION_NOT_CONFIGURED"
