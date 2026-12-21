"""
抖店开放平台接入骨架（发货承诺 SLA 校验 + 退款状态互斥防资损）。
"""

from dataclasses import dataclass
from datetime import datetime

from backend.app.config import Settings, get_settings


@dataclass(frozen=True)
class DouyinOrderGuardInfo:
    order_no: str
    promised_ship_deadline: datetime | None
    has_active_refund: bool
    refund_status: str | None = None


class DouyinShopClient:
    """
    抖店开放平台客户端骨架：
    - get_order_guard_info(): 在异常诊断与补发审批前，实时获取：
      1) 抖店真实承诺最晚发货时间（用于提前预警防延迟发货赔付）
      2) 是否存在进行中/已完成的仅退款或退货退款单（存在退款时熔断禁止补发）
    """

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    @property
    def is_configured(self) -> bool:
        return bool(
            self.settings.douyin_app_key.strip()
            and self.settings.douyin_app_secret.strip()
            and self.settings.douyin_shop_id.strip()
        )

    def get_order_guard_info(self, order_no: str) -> DouyinOrderGuardInfo:
        if not self.is_configured:
            raise RuntimeError(
                "抖店开放平台尚未配置（请在 .env 中填写 DOUYIN_APP_KEY / DOUYIN_APP_SECRET / DOUYIN_SHOP_ID）"
            )
        # TODO: 替换为真实抖店 /order/orderDetail 与 /afterSale/List 调用
        return DouyinOrderGuardInfo(
            order_no=order_no,
            promised_ship_deadline=None,
            has_active_refund=False,
            refund_status=None,
        )
