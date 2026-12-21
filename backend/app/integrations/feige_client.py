"""
抖店「飞鸽」客服平台接入骨架（预留插槽）。
后续拿到抖店/飞鸽开放平台资质后，在此补全真实签名与消息回传实现。
"""

from dataclasses import dataclass
import hashlib
import hmac

from backend.app.config import Settings, get_settings


@dataclass(frozen=True)
class FeigeInboundMessage:
    conversation_id: str
    buyer_open_id: str
    order_no: str | None
    content: str


class FeigeClient:
    """
    飞鸽客服消息客户端骨架：
    1. verify_webhook_signature(): 校验飞鸽 Webhook 回调签名，防止伪造推送
    2. send_reply_message(): 客服确认后，将智能助手生成的答复回传给买家对话
    """

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    @property
    def is_configured(self) -> bool:
        return bool(
            self.settings.feige_app_key.strip()
            and self.settings.feige_app_secret.strip()
            and self.settings.feige_shop_id.strip()
        )

    def verify_webhook_signature(self, raw_body: bytes, signature: str) -> bool:
        secret = self.settings.feige_webhook_secret.strip()
        if not secret or not signature:
            return False
        expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, signature.strip().lower())

    def send_reply_message(self, conversation_id: str, text: str) -> dict:
        """
        接入真实飞鸽发送消息 API 时，在此调用抖店开放平台飞鸽发消息接口：
        - 必须使用 OAuth access_token
        - 建议先由客服在 OrderPilot 工作台预览/点确认后再发送，避免 AI 误发承诺
        """
        if not self.is_configured:
            raise RuntimeError(
                "飞鸽接口尚未配置（请在 .env 中填写 FEIGE_APP_KEY / FEIGE_APP_SECRET / FEIGE_SHOP_ID）"
            )
        # TODO: 替换为真实抖店/飞鸽消息发送 HTTP 请求
        return {
            "sent": False,
            "conversation_id": conversation_id,
            "preview_length": len(text),
            "note": "stub_ready_for_production_api",
        }
