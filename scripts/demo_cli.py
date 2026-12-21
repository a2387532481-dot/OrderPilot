r"""
OrderPilot 端到端命令行演示脚本。
展示：健康检查 -> 多 Agent 协作排查 ORD001 -> 自动提交待审批补发单 -> 校验防重 -> 审批通过 -> 查看看板指标。
用法：
  .\.venv\Scripts\python.exe scripts\demo_cli.py
"""

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from fastapi.testclient import TestClient

from backend.app.database.init_db import init_db
from backend.app.database.session import get_session_factory
from backend.app.main import app
from scripts.seed_data import seed_database


def main() -> None:
    init_db()
    with get_session_factory()() as db:
        seed_database(db)

    with TestClient(app) as client:
        print("=== 1. 服务健康检查与已加载 Skill ===")
        health = client.get("/health").json()
        print(health)

        print("\n=== 2. 多 Agent 协作处理自然语言提问（ORD001） ===")
        chat = client.post(
            "/api/v1/assistant/chat",
            json={
                "message": "我的订单 ORD001 三天没有发货了，帮我排查异常并申请补发",
                "allow_reship_proposal": True,
            },
        ).json()
        print(f"引擎模式: {chat['engine_mode']} ({chat['model_name']})")
        print(f"识别意图: {chat['intent']} | 命中 Skill: {chat['applied_skills']}")
        print("协作步骤:")
        for idx, step in enumerate(chat["steps"], start=1):
            print(f"  {idx}. [{step['agent_name']}] {step['tool_name']} ({step['status']}, {step['duration_ms']}ms) -> {step['summary']}")
        print("\n最终中文回复:\n" + chat["reply"])

        print("\n=== 3. 实时看板指标聚合 ===")
        metrics = client.get("/api/v1/dashboard/metrics").json()
        print(
            f"总订单: {metrics['total_orders']} | 异常订单: {metrics['exception_orders']} | "
            f"待审批补发: {metrics['pending_approvals']} | Agent 工具成功率: {metrics['agent_metrics']['success_rate']}%"
        )


if __name__ == "__main__":
    main()
