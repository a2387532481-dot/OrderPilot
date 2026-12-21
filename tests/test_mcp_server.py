import json
import os
from pathlib import Path
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.asyncio
async def test_mcp_server_discovery_and_all_six_tools(test_db_path: Path) -> None:
    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite:///{test_db_path.as_posix()}"
    env["LLM_MODE"] = "mock"
    env["PYTHONPATH"] = str(PROJECT_ROOT)

    server_params = StdioServerParameters(
        command=sys.executable,
        args=[str(PROJECT_ROOT / "mcp_server" / "server.py")],
        env=env,
    )

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            # 1. 工具发现校验（6 个工具完整对称，且无审批越权工具）
            tools_result = await session.list_tools()
            tool_names = {t.name for t in tools_result.tools}
            assert tool_names == {
                "list_orders",
                "query_order",
                "query_logistics",
                "check_order_exception",
                "create_reship_request",
                "query_agent_logs",
            }

            async def call_json(name: str, arguments: dict) -> dict:
                res = await session.call_tool(name, arguments=arguments)
                assert res.content, f"Tool {name} returned empty content"
                return json.loads(res.content[0].text)

            # 2. list_orders
            listed = await call_json("list_orders", {"exception_only": True, "limit": 5})
            assert listed["ok"] is True
            assert listed["data"]["total"] >= 10

            # 3. query_order
            order_res = await call_json("query_order", {"order_no": "ORD004"})
            assert order_res["ok"] is True
            assert order_res["data"]["order_no"] == "ORD004"

            # 4. query_logistics
            log_res = await call_json("query_logistics", {"order_no": "ORD004"})
            assert log_res["ok"] is True
            assert log_res["data"]["logistics"]["status"] == "lost"

            # 5. check_order_exception
            exc_res = await call_json("check_order_exception", {"order_no": "ORD004"})
            assert exc_res["ok"] is True
            assert exc_res["data"]["exception_type"] == "package_lost"

            # 6. create_reship_request（创建 pending 单 + 二次调用防重拦截）
            create_res = await call_json(
                "create_reship_request",
                {"order_no": "ORD004", "reason": "MCP 工具核验丢件后提交待审批补发", "requested_by": "external_ide"},
            )
            assert create_res["ok"] is True
            assert create_res["data"]["status"] == "pending"
            assert create_res["data"]["requested_by"] == "mcp:external_ide"

            dup_res = await call_json(
                "create_reship_request",
                {"order_no": "ORD004", "reason": "重复补发测试"},
            )
            assert dup_res["ok"] is False
            assert dup_res["error"]["code"] == "DUPLICATE_RESHIP_REQUEST"

            # 7. query_agent_logs（验证上述 MCP 调用均已写入审计日志）
            logs_res = await call_json("query_agent_logs", {"agent_name": "mcp_server", "limit": 20})
            assert logs_res["ok"] is True
            assert logs_res["data"]["total"] >= 5
