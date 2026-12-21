from fastapi import APIRouter, Depends, Header, Request
from pydantic import BaseModel

from backend.app.config import Settings, get_settings
from backend.app.core.exceptions import AppException
from backend.app.integrations.douyin_shop_client import DouyinShopClient
from backend.app.integrations.feige_client import FeigeClient
from backend.app.integrations.jackyun_erp_adapter import JackyunERPAdapter


router = APIRouter(tags=["integrations"])


class IntegrationStatusItem(BaseModel):
    key: str
    name: str
    role: str
    configured: bool
    code_location: str
    env_vars: list[str]
    note: str


class IntegrationStatusResponse(BaseModel):
    items: list[IntegrationStatusItem]


@router.get("/integrations/status", response_model=IntegrationStatusResponse)
def get_integrations_status(
    settings: Settings = Depends(get_settings),
) -> IntegrationStatusResponse:
    feige = FeigeClient(settings)
    douyin = DouyinShopClient(settings)
    jackyun = JackyunERPAdapter(settings)
    return IntegrationStatusResponse(
        items=[
            IntegrationStatusItem(
                key="feige",
                name="抖店 · 飞鸽客服",
                role="接收买家催单消息 / 回传客服确认后的安抚答复",
                configured=feige.is_configured,
                code_location="backend/app/integrations/feige_client.py + api/webhooks.py",
                env_vars=["FEIGE_APP_KEY", "FEIGE_APP_SECRET", "FEIGE_SHOP_ID", "FEIGE_WEBHOOK_SECRET"],
                note="支持 Webhook 推送接入或作为抖店工作台外部侧边栏页面嵌入",
            ),
            IntegrationStatusItem(
                key="douyin_shop",
                name="抖店开放平台",
                role="获取真实承诺发货截止时间（防赔付）与退款互斥校验（防资损）",
                configured=douyin.is_configured,
                code_location="backend/app/integrations/douyin_shop_client.py",
                env_vars=["DOUYIN_APP_KEY", "DOUYIN_APP_SECRET", "DOUYIN_SHOP_ID"],
                note="补发建单与主管审批前实时校验无退款单，避免退了款还补发",
            ),
            IntegrationStatusItem(
                key="jackyun_erp",
                name="吉客云 ERP",
                role="真实全渠道订单/库存/物流查询，审批通过后幂等下推仓库补发出库",
                configured=jackyun.is_configured,
                code_location="backend/app/integrations/jackyun_erp_adapter.py",
                env_vars=["JACKYUN_BASE_URL", "JACKYUN_APP_KEY", "JACKYUN_APP_SECRET"],
                note="实现 ERPAdapter 抽象接口，替换默认模拟适配器即可无缝切换",
            ),
        ]
    )


@router.post("/webhooks/feige")
async def feige_webhook_receiver(
    request: Request,
    x_feige_signature: str | None = Header(default=None, alias="X-Feige-Signature"),
    settings: Settings = Depends(get_settings),
) -> dict:
    """
    预留飞鸽客服消息 Webhook 接收入口：
    1. 未配置 FEIGE_WEBHOOK_SECRET 时明确返回 503，防止未鉴权回调被滥用；
    2. 校验签名通过后，可直接解析订单号并转发给 SupervisorAgent 生成建议答复与待审批单。
    """
    feige = FeigeClient(settings)
    if not settings.feige_webhook_secret.strip():
        raise AppException(
            code="INTEGRATION_NOT_CONFIGURED",
            message="飞鸽 Webhook 尚未配置密钥（请在本地 .env 中配置 FEIGE_WEBHOOK_SECRET 后启用）",
            status_code=503,
        )
    raw = await request.body()
    if not x_feige_signature or not feige.verify_webhook_signature(raw, x_feige_signature):
        raise AppException(
            code="INVALID_WEBHOOK_SIGNATURE",
            message="飞鸽回调签名校验失败",
            status_code=401,
        )
    return {"accepted": True, "message": "签名校验通过，可在此接入 SupervisorAgent 自动生成草稿回复"}
