from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


ExceptionType = Literal[
    "unshipped_timeout",
    "transit_stalled",
    "customs_hold",
    "carrier_exception",
    "package_lost",
]
RiskLevel = Literal["none", "low", "medium", "high"]


class OrderItemSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sku: str
    product_name: str
    quantity: int
    unit_price: Decimal


class LogisticsSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    order_no: str
    tracking_no: str | None = None
    carrier: str
    status: str
    last_location: str | None = None
    last_event: str | None = None
    last_updated_at: datetime


class OrderExceptionResult(BaseModel):
    order_no: str
    is_exception: bool
    exception_type: ExceptionType | None = None
    exception_label: str = "正常"
    risk_level: RiskLevel = "none"
    stalled_hours: float = 0.0
    reason: str
    suggested_action: str


class ReshipBriefSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    request_no: str
    order_no: str
    status: str
    risk_level: str
    reason: str
    requested_by: str
    approver: str | None = None
    approval_comment: str | None = None
    approved_at: datetime | None = None
    created_at: datetime


class OrderSummarySchema(BaseModel):
    order_no: str
    customer_id: str
    customer_name: str
    channel: str
    total_amount: Decimal
    currency: str
    status: str
    shipping_region: str
    created_at: datetime
    updated_at: datetime
    item_count: int
    primary_product: str
    logistics_status: str | None = None
    is_exception: bool
    exception_type: ExceptionType | None = None
    risk_level: RiskLevel = "none"
    has_active_reship: bool = False


class OrderDetailSchema(BaseModel):
    order_no: str
    customer_id: str
    customer_name: str
    channel: str
    total_amount: Decimal
    currency: str
    status: str
    shipping_region: str
    created_at: datetime
    updated_at: datetime
    items: list[OrderItemSchema] = Field(default_factory=list)
    logistics: LogisticsSchema | None = None
    exception: OrderExceptionResult
    reship_requests: list[ReshipBriefSchema] = Field(default_factory=list)


class OrderListResponse(BaseModel):
    items: list[OrderSummarySchema]
    total: int


class LogisticsWithExceptionResponse(BaseModel):
    order_no: str
    logistics: LogisticsSchema | None = None
    exception: OrderExceptionResult
