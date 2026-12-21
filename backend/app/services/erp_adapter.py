from abc import ABC, abstractmethod

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from backend.app.database.models import Logistics, Order


class ERPAdapter(ABC):
    """
    外部 ERP / WMS 抽象适配接口。
    第一版默认通过 SQLiteMockERPAdapter 读取本地模拟电商数据，
    后续可直接替换为真实多渠道 ERP REST API 或外部 MCP 实现。
    """

    @abstractmethod
    def get_order_by_no(self, order_no: str) -> Order | None:
        raise NotImplementedError

    @abstractmethod
    def list_orders(
        self,
        *,
        status: str | None = None,
        channel: str | None = None,
        search: str | None = None,
    ) -> list[Order]:
        raise NotImplementedError

    @abstractmethod
    def get_logistics_by_order_no(self, order_no: str) -> Logistics | None:
        raise NotImplementedError


class SQLiteMockERPAdapter(ERPAdapter):
    """基于本地 SQLite 模拟数据库的默认 ERP 适配器实现。"""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_order_by_no(self, order_no: str) -> Order | None:
        normalized = order_no.strip().upper()
        stmt = (
            select(Order)
            .where(Order.order_no == normalized)
            .options(
                selectinload(Order.items),
                selectinload(Order.logistics),
                selectinload(Order.reship_requests),
            )
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def list_orders(
        self,
        *,
        status: str | None = None,
        channel: str | None = None,
        search: str | None = None,
    ) -> list[Order]:
        stmt = (
            select(Order)
            .options(
                selectinload(Order.items),
                selectinload(Order.logistics),
                selectinload(Order.reship_requests),
            )
            .order_by(Order.created_at.desc(), Order.order_no.asc())
        )
        if status:
            stmt = stmt.where(Order.status == status.strip())
        if channel:
            stmt = stmt.where(Order.channel == channel.strip())
        orders = list(self.db.execute(stmt).scalars().all())
        if search:
            kw = search.strip().lower()
            orders = [
                order
                for order in orders
                if kw in order.order_no.lower()
                or kw in order.customer_id.lower()
                or kw in order.channel.lower()
                or any(kw in item.product_name.lower() or kw in item.sku.lower() for item in order.items)
            ]
        return orders

    def get_logistics_by_order_no(self, order_no: str) -> Logistics | None:
        normalized = order_no.strip().upper()
        stmt = select(Logistics).where(Logistics.order_no == normalized)
        return self.db.execute(stmt).scalar_one_or_none()
