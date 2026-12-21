from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


ReshipStatus = Literal["pending", "approved", "rejected"]
ReshipRiskLevel = Literal["low", "medium", "high"]


class ReshipRequestCreate(BaseModel):
    order_no: str = Field(..., min_length=3, max_length=32, description="订单编号")
    reason: str = Field(..., min_length=4, max_length=500, description="补发原因说明")


class ApprovalActionRequest(BaseModel):
    comment: str = Field(default="", max_length=500, description="审批意见")


class ReshipRequestDetail(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    request_no: str
    order_no: str
    reason: str
    risk_level: str
    requested_by: str
    status: str
    approver: str | None = None
    approval_comment: str | None = None
    approved_at: datetime | None = None
    created_at: datetime
    order_channel: str | None = None
    order_amount: str | None = None
    order_currency: str | None = None


class ReshipRequestListResponse(BaseModel):
    items: list[ReshipRequestDetail]
    total: int
