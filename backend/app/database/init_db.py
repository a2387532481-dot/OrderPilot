from sqlalchemy import Engine

from backend.app.database import models  # noqa: F401 - 确保所有模型注册到 Base.metadata
from backend.app.database.session import Base, get_engine


def init_db(engine: Engine | None = None) -> None:
    target_engine = engine or get_engine()
    Base.metadata.create_all(bind=target_engine)
