import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.security import redact_sensitive_data
from backend.app.database.models import OrderItem, ReshipRequest
from tests.conftest import APPROVER_HEADERS, OPERATOR_HEADERS


def test_health_and_loaded_skills(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["database"] == "connected"
    assert body["llm_mode"] == "mock"
    assert body["engine_mode"] == "mock_fallback"
    assert body["model_name"] == "deterministic-planner"
    assert "order-exception-triage" in body["loaded_skills"]
    assert "reship-risk-control" in body["loaded_skills"]


def test_sqlite_pragmas_and_foreign_key_enforcement(db_session: Session) -> None:
    fk_enabled = db_session.execute(text("PRAGMA foreign_keys;")).scalar_one()
    journal_mode = db_session.execute(text("PRAGMA journal_mode;")).scalar_one()
    assert fk_enabled == 1
    assert str(journal_mode).lower() == "wal"

    orphan_item = OrderItem(
        order_no="ORD-NON-EXISTENT",
        sku="SKU-BAD",
        product_name="非法孤儿商品",
        quantity=1,
        unit_price=10,
    )
    db_session.add(orphan_item)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_orders_list_detail_and_five_exception_types(client: TestClient) -> None:
    list_resp = client.get("/api/v1/orders?limit=50")
    assert list_resp.status_code == 200
    data = list_resp.json()
    assert data["total"] == 32
    assert len(data["items"]) == 32

    exc_only_resp = client.get("/api/v1/orders?exception_only=true")
    assert exc_only_resp.status_code == 200
    assert exc_only_resp.json()["total"] >= 10

    expected_cases = {
        "ORD001": "unshipped_timeout",
        "ORD002": "transit_stalled",
        "ORD003": "customs_hold",
        "ORD004": "package_lost",
        "ORD005": "carrier_exception",
    }
    for order_no, expected_type in expected_cases.items():
        r = client.get(f"/api/v1/orders/{order_no}/exception")
        assert r.status_code == 200
        exc = r.json()
        assert exc["is_exception"] is True
        assert exc["exception_type"] == expected_type

    normal_resp = client.get("/api/v1/orders/ORD016/exception")
    assert normal_resp.status_code == 200
    assert normal_resp.json()["is_exception"] is False

    not_found = client.get("/api/v1/orders/ORD999")
    assert not_found.status_code == 404
    assert not_found.json()["error"]["code"] == "ORDER_NOT_FOUND"


def test_reship_creation_prevents_spoofing_and_duplicates(client: TestClient) -> None:
    # 无认证头必须拒绝
    unauth = client.post(
        "/api/v1/reship-requests",
        json={"order_no": "ORD001", "reason": "超72小时未发货申请补发"},
    )
    assert unauth.status_code == 401
    assert unauth.json()["error"]["code"] == "AUTH_REQUIRED"

    # 尝试伪造 requested_by，服务端必须强制覆盖为 X-User-Id
    create_resp = client.post(
        "/api/v1/reship-requests",
        headers=OPERATOR_HEADERS,
        json={
            "order_no": "ORD001",
            "reason": "超72小时未发货，客户要求优先补发",
            "requested_by": "mgr_spoofed",
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert created["order_no"] == "ORD001"
    assert created["status"] == "pending"
    assert created["requested_by"] == "op_tester"
    assert created["request_no"].startswith("RSP-")

    # 同一订单再次申请必须被防重拦截返回 409
    dup_resp = client.post(
        "/api/v1/reship-requests",
        headers=OPERATOR_HEADERS,
        json={"order_no": "ORD001", "reason": "重复提交补发请求"},
    )
    assert dup_resp.status_code == 409
    assert dup_resp.json()["error"]["code"] == "DUPLICATE_RESHIP_REQUEST"

    # 取消订单与正常已签收订单禁止发起补发
    cancelled_resp = client.post(
        "/api/v1/reship-requests",
        headers=OPERATOR_HEADERS,
        json={"order_no": "ORD023", "reason": "尝试对取消订单补发"},
    )
    assert cancelled_resp.status_code == 400
    assert cancelled_resp.json()["error"]["code"] == "ORDER_CANCELLED"

    delivered_resp = client.post(
        "/api/v1/reship-requests",
        headers=OPERATOR_HEADERS,
        json={"order_no": "ORD016", "reason": "尝试对正常签收订单补发"},
    )
    assert delivered_resp.status_code == 400
    assert delivered_resp.json()["error"]["code"] == "ORDER_ALREADY_DELIVERED"


def test_partial_unique_index_blocks_concurrent_duplicate_in_db(db_session: Session) -> None:
    # ORD006 已预置一条 pending 补发申请，数据库层直接插入第二条 pending 必须触发 IntegrityError
    dup = ReshipRequest(
        request_no="RSP-20261221-CONCUR01",
        order_no="ORD006",
        reason="绕过前置校验的并发插入测试",
        risk_level="medium",
        requested_by="op_concur",
        status="pending",
    )
    db_session.add(dup)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_approval_role_token_binding_and_rejected_reapply(client: TestClient) -> None:
    # 找到 ORD006 预置的 pending 申请
    pending_list = client.get("/api/v1/reship-requests?status=pending&order_no=ORD006").json()
    assert pending_list["total"] == 1
    req_id = pending_list["items"][0]["id"]

    # 1. 普通 operator 不能审批
    op_try = client.post(
        f"/api/v1/reship-requests/{req_id}/approve",
        headers=OPERATOR_HEADERS,
        json={"comment": "试图越权审批"},
    )
    assert op_try.status_code == 403
    assert op_try.json()["error"]["code"] == "APPROVER_ROLE_REQUIRED"

    # 2. 用 operator 的 token 伪造 approver role 必须 403
    spoof_try = client.post(
        f"/api/v1/reship-requests/{req_id}/approve",
        headers={
            "X-User-Role": "approver",
            "X-Auth-Token": "operator-demo-token",
            "X-User-Id": "fake_mgr",
        },
        json={"comment": "混用令牌尝试绕过"},
    )
    assert spoof_try.status_code == 403
    assert spoof_try.json()["error"]["code"] == "INVALID_AUTH_TOKEN"

    # 3. 合法 approver 批准成功
    ok_resp = client.post(
        f"/api/v1/reship-requests/{req_id}/approve",
        headers=APPROVER_HEADERS,
        json={"comment": "确认超期未发，同意补发"},
    )
    assert ok_resp.status_code == 200
    assert ok_resp.json()["status"] == "approved"
    assert ok_resp.json()["approver"] == "mgr_tester"

    # 4. 已批准记录禁止重复审批
    again_resp = client.post(
        f"/api/v1/reship-requests/{req_id}/reject",
        headers=APPROVER_HEADERS,
        json={"comment": "尝试覆盖已审批单"},
    )
    assert again_resp.status_code == 409
    assert again_resp.json()["error"]["code"] == "INVALID_RESHIP_STATE"

    # 5. ORD008 历史申请为 rejected，应允许重新发起新补发申请
    reapply = client.post(
        "/api/v1/reship-requests",
        headers=OPERATOR_HEADERS,
        json={"order_no": "ORD008", "reason": "二次派送仍失败，重新提报补发申请"},
    )
    assert reapply.status_code == 201
    assert reapply.json()["status"] == "pending"


def test_dashboard_metrics_and_redaction(client: TestClient) -> None:
    metrics_resp = client.get("/api/v1/dashboard/metrics")
    assert metrics_resp.status_code == 200
    metrics = metrics_resp.json()
    assert metrics["total_orders"] == 32
    assert metrics["exception_orders"] >= 10
    assert metrics["pending_approvals"] == 1
    assert len(metrics["exception_breakdown"]) == 5
    assert metrics["agent_metrics"]["total_tasks"] >= 3

    redacted = redact_sensitive_data(
        {
            "api_key": "sk-secret1234567890",
            "authorization": "Bearer token_abc",
            "customer_name": "陈明远",
            "tracking_no": "TRK261200001OP",
            "note": "联系 sk-abcdefghijklmnop 或 Bearer my_token_value",
        }
    )
    assert redacted["api_key"] == "[REDACTED]"
    assert redacted["authorization"] == "[REDACTED]"
    assert redacted["customer_name"] == "陈*远"
    assert redacted["tracking_no"] == "TRK2****01OP"
    assert "sk-" not in redacted["note"]
    assert "my_token_value" not in redacted["note"]
