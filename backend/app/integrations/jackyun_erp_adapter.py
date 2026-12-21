"""
吉客云 ERP 真实适配器骨架（实现已有 ERPAdapter 抽象接口）。
上线对接真实吉客云时，补全签名算法与接口映射后，在 OrderService/ReshipService 中替换默认适配器即可。
"""

import hashlib
from typing import Any

from backend.app.config import Settings, get_settings
from backend.app.database.models import Logistics, Order
from backend.app.services.erp_adapter import ERPAdapter


class JackyunERPAdapter(ERPAdapter):
    """
    吉客云开放平台适配器骨架：
    - 读操作：查询销售订单与发货物流轨迹（供 OrderAgent / LogisticsAgent 复用）
    - 写操作：仅在审批主管点击「批准补发」后调用 push_approved_reship() 下推仓库出库，
      必须携带 request_no 作为外部幂等单号防止重复出库。
    """

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    @property
    def is_configured(self) -> bool:
        return bool(self.settings.jackyun_app_key.strip() and self.settings.jackyun_app_secret.strip())

    def sign_params(self, params: dict[str, Any]) -> str:
        """示例签名工具（实际上线时请严格对照吉客云最新版开放平台签名文档微调拼接格式）。"""
        secret = self.settings.jackyun_app_secret.strip()
        joined = "".join(f"{k}{params[k]}" for k in sorted(params.keys()) if params[k] is not None)
        raw = f"{secret}{joined}{secret}"
        return hashlib.md5(raw.encode("utf-8")).hexdigest().lower()

    def get_order_by_no(self, order_no: str) -> Order | None:
        if not self.is_configured:
            raise RuntimeError("吉客云 ERP 尚未配置（请在 .env 中填写 JACKYUN_APP_KEY / JACKYUN_APP_SECRET）")
        # TODO: 调用吉客云 erp.trade.list / 销售订单查询接口并映射为 Order 对象
        raise NotImplementedError("请根据公司吉客云账号版本补全订单查询接口映射")

    def list_orders(
        self,
        *,
        status: str | None = None,
        channel: str | None = None,
        search: str | None = None,
    ) -> list[Order]:
        # 生产建议：批量列表与看板直接读定时增量同步到本地 MySQL/PostgreSQL 的表，避免触发 ERP QPS 限流
        raise NotImplementedError("建议由定时增量同步任务拉取至本地库供批量列表查询")

    def get_logistics_by_order_no(self, order_no: str) -> Logistics | None:
        if not self.is_configured:
            raise RuntimeError("吉客云 ERP 尚未配置")
        # TODO: 调用吉客云发货单/物流查询接口
        raise NotImplementedError("请根据公司吉客云账号版本补全发货物流查询映射")

    def push_approved_reship(self, *, request_no: str, order_no: str, reason: str) -> dict[str, Any]:
        """
        人工审批通过后的真实下推入口：
        在 backend/app/services/reship_service.py 的 approve_request() 成功提交前/后调用，
        使用 request_no 作为外部幂等键，确保同一补发单绝不重复出库。
        """
        if not self.is_configured:
            raise RuntimeError("吉客云 ERP 尚未配置")
        # TODO: 调用吉客云创建售后/补发单 API
        return {
            "pushed": False,
            "idempotency_key": request_no,
            "order_no": order_no,
            "reason": reason,
            "note": "stub_ready_for_production_api",
        }
