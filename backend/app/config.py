from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ENV_FILE = PROJECT_ROOT / ".env"


class Settings(BaseSettings):
    """OrderPilot 应用配置（通过环境变量或本地 .env 注入，严禁在代码中硬编码密钥）。"""

    model_config = SettingsConfigDict(
        env_file=str(DEFAULT_ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # LLM 运行模式与兼容 OpenAI 协议配置
    llm_mode: Literal["auto", "real", "mock"] = Field(default="auto", alias="LLM_MODE")
    llm_base_url: str = Field(default="https://api.deepseek.com/v1", alias="LLM_BASE_URL")
    llm_api_key: str = Field(default="", alias="LLM_API_KEY")
    llm_model: str = Field(default="deepseek-chat", alias="LLM_MODEL")
    llm_timeout_seconds: float = Field(default=30.0, alias="LLM_TIMEOUT_SECONDS")
    llm_max_retries: int = Field(default=2, alias="LLM_MAX_RETRIES")

    # 数据库配置
    database_url: str = Field(default="sqlite:///./data/orderpilot.db", alias="DATABASE_URL")

    # 异常判定阈值（小时）
    unshipped_alert_hours: int = Field(default=48, alias="UNSHIPPED_ALERT_HOURS")
    transit_stall_alert_hours: int = Field(default=72, alias="TRANSIT_STALL_ALERT_HOURS")

    # Agent 保护参数
    agent_max_steps: int = Field(default=8, alias="AGENT_MAX_STEPS")
    tool_timeout_seconds: float = Field(default=15.0, alias="TOOL_TIMEOUT_SECONDS")

    # 演示环境角色与令牌强绑定配置
    demo_operator_token: str = Field(default="operator-demo-token", alias="DEMO_OPERATOR_TOKEN")
    demo_approver_token: str = Field(default="approver-demo-token", alias="DEMO_APPROVER_TOKEN")

    # 服务与跨域配置
    backend_host: str = Field(default="127.0.0.1", alias="BACKEND_HOST")
    backend_port: int = Field(default=8000, alias="BACKEND_PORT")
    cors_origins: str = Field(
        default="http://localhost:3000,http://127.0.0.1:3000",
        alias="CORS_ORIGINS",
    )

    # 外部平台接入预留配置（飞鸽 / 抖店 / 吉客云，均不对外暴露明文密钥）
    feige_app_key: str = Field(default="", alias="FEIGE_APP_KEY")
    feige_app_secret: str = Field(default="", alias="FEIGE_APP_SECRET")
    feige_shop_id: str = Field(default="", alias="FEIGE_SHOP_ID")
    feige_webhook_secret: str = Field(default="", alias="FEIGE_WEBHOOK_SECRET")

    douyin_app_key: str = Field(default="", alias="DOUYIN_APP_KEY")
    douyin_app_secret: str = Field(default="", alias="DOUYIN_APP_SECRET")
    douyin_shop_id: str = Field(default="", alias="DOUYIN_SHOP_ID")

    jackyun_base_url: str = Field(
        default="https://open.jackyun.com/open/openapi/do",
        alias="JACKYUN_BASE_URL",
    )
    jackyun_app_key: str = Field(default="", alias="JACKYUN_APP_KEY")
    jackyun_app_secret: str = Field(default="", alias="JACKYUN_APP_SECRET")

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def skills_dir(self) -> Path:
        return PROJECT_ROOT / "skills"

    def resolve_database_url(self) -> str:
        """将相对路径的 sqlite:///./... 统一锚定到项目根目录，避免因工作目录不同导致库文件分裂。"""
        if self.database_url.startswith("sqlite:///./"):
            relative_path = self.database_url.removeprefix("sqlite:///./")
            absolute_path = (PROJECT_ROOT / relative_path).resolve()
            return f"sqlite:///{absolute_path.as_posix()}"
        return self.database_url

    def resolve_llm_runtime(self) -> tuple[Literal["real_llm", "mock_fallback"], str]:
        """将 LLM_MODE 三态统一映射为 (engine_mode, model_name)。"""
        has_key = bool(self.llm_api_key and self.llm_api_key.strip())
        if self.llm_mode == "mock":
            return "mock_fallback", "deterministic-planner"
        if self.llm_mode == "real":
            return "real_llm", self.llm_model
        # auto 模式
        if has_key:
            return "real_llm", self.llm_model
        return "mock_fallback", "deterministic-planner"

    @property
    def has_llm_api_key(self) -> bool:
        return bool(self.llm_api_key and self.llm_api_key.strip())


@lru_cache
def get_settings() -> Settings:
    return Settings()
