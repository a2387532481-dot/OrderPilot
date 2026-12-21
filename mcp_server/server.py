"""
OrderPilot 官方 Python MCP Server（本地 stdio 传输）。
直接复用 backend.app.services 中的业务逻辑，绝不重复实现业务规则。
权限边界：作为受控内部协议入口，仅允许只读查询与创建 status='pending' 补发申请，
不提供审批或修改订单状态的工具。
"""

from pathlib import Path
import sys
import time
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

try:
    from mcp.server.mcpserver import MCPServer
except ImportError:
    from mcp.server.fastmcp import FastMCP as MCPServer  # type: ignore[no-redef]

from backend.app.config import get_settings
from backend.app.core.exceptions import AppException
from backend.app.database.init_db import init_db
from backend.app.database.session import get_session_factory
from backend.app.services.log_service import LogService
from backend.app.services.logistics_service import LogisticsService
from backend.app.services.order_service import OrderService
from backend.app.services.reship_service import ReshipService


mcp = MCPServer("OrderPilot")


def _execute_logged(tool_name: str, input_data: dict[str, Any], fn) -> dict[str, Any]:
    init_db()
    settings = get_settings()
    t0 = time.perf_counter()
    with get_session_factory()() as db:
        log_service = LogService(db)
        try:
            result = fn(db, settings)
            elapsed = max(1, int((time.perf_counter() - t0) * 1000))
            log_service.record_tool_log(
                agent_name="mcp_server",
                tool_name=tool_name,
                status="success",
                duration_ms=elapsed,
                input_data=input_data,
                output_data={"ok": True},
            )
            return {"ok": True, "data": result}
        except AppException as exc:
            elapsed = max(1, int((time.perf_counter() - t0) * 1000))
            log_service.record_tool_log(
                agent_name="mcp_server",
                tool_name=tool_name,
                status="blocked" if exc.status_code in (400, 403, 409) else "failed",
                duration_ms=elapsed,
                input_data=input_data,
                error_summary=exc.message,
            )
            return {
                "ok": False,
                "error": {"code": exc.code, "message": exc.message, "details": exc.details},
            }


@mcp.tool()
def list_orders(
    status: str | None = None,
    channel: str | None = None,
    exception_only: bool = False,
    search: str | None = None,
    limit: int = 20,
) -> dict[str, Any]:
    """检索多渠道订单列表与异常概览。"""
    clamped_limit = max(1, min(limit, 100))
    return _execute_logged(
        "list_orders",
        {
            "status": status,
            "channel": channel,
            "exception_only": exception_only,
            "search": search,
            "limit": clamped_limit,
        },
        lambda db, settings: OrderService(db, settings=settings)
        .list_orders(
            status=status,
            channel=channel,
            exception_only=exception_only,
            search=search,
            limit=clamped_limit,
        )
        .model_dump(mode="json"),
    )


@mcp.tool()
def query_order(order_no: str) -> dict[str, Any]:
    """根据订单编号查询订单主信息、商品明细、物流及历史补发记录。"""
    return _execute_logged(
        "query_order",
        {"order_no": order_no},
        lambda db, settings: OrderService(db, settings=settings)
        .get_order_detail(order_no)
        .model_dump(mode="json"),
    )


@mcp.tool()
def query_logistics(order_no: str) -> dict[str, Any]:
    """查询指定订单的物流状态、最近轨迹与异常诊断结果。"""
    return _execute_logged(
        "query_logistics",
        {"order_no": order_no},
        lambda db, settings: LogisticsService(db, settings=settings)
        .get_order_logistics(order_no)
        .model_dump(mode="json"),
    )


@mcp.tool()
def check_order_exception(order_no: str) -> dict[str, Any]:
    """按可配置规则诊断指定订单是否存在未发货超时、物流停滞、清关滞留、承运商异常或丢件。"""
    return _execute_logged(
        "check_order_exception",
        {"order_no": order_no},
        lambda db, settings: OrderService(db, settings=settings)
        .check_order_exception(order_no)
        .model_dump(mode="json"),
    )


@mcp.tool()
def create_reship_request(
    order_no: str,
    reason: str,
    requested_by: str = "mcp_client",
) -> dict[str, Any]:
    """创建待审批的售后补发申请（仅生成 pending 状态，不绕过人工审批，强制防重）。"""
    safe_requester = requested_by.strip() or "mcp_client"
    if not safe_requester.startswith("mcp"):
        safe_requester = f"mcp:{safe_requester}"
    return _execute_logged(
        "create_reship_request",
        {"order_no": order_no, "reason": reason, "requested_by": safe_requester},
        lambda db, settings: ReshipService(db, settings=settings)
        .create_reship_request(
            order_no=order_no,
            reason=reason,
            requested_by=safe_requester,
        )
        .model_dump(mode="json"),
    )


@mcp.tool()
def query_agent_logs(
    limit: int = 20,
    agent_name: str | None = None,
    tool_name: str | None = None,
    status: str | None = None,
    task_id: str | None = None,
) -> dict[str, Any]:
    """查询 Agent 与 MCP 工具执行追踪日志（默认按时间倒序）。"""
    clamped_limit = max(1, min(limit, 100))
    return _execute_logged(
        "query_agent_logs",
        {
            "limit": clamped_limit,
            "agent_name": agent_name,
            "tool_name": tool_name,
            "status": status,
            "task_id": task_id,
        },
        lambda db, _settings: LogService(db)
        .list_logs(
            limit=clamped_limit,
            agent_name=agent_name,
            tool_name=tool_name,
            status=status,
            task_id=task_id,
        )
        .model_dump(mode="json"),
    )


if __name__ == "__main__":
    mcp.run(transport="stdio")
