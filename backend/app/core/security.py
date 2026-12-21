import hmac
import re
from dataclasses import dataclass
from typing import Any, Literal

from fastapi import Depends, Header

from backend.app.config import Settings, get_settings
from backend.app.core.exceptions import AppException


UserRole = Literal["operator", "approver"]

_SENSITIVE_KEY_TOKENS = ("key", "token", "secret", "authorization", "password", "credential")
_USER_ID_PATTERN = re.compile(r"^[A-Za-z0-9_.:-]{2,64}$")


@dataclass(frozen=True)
class ActorContext:
    user_id: str
    role: UserRole


def _safe_equals(left: str, right: str) -> bool:
    return hmac.compare_digest(left.encode("utf-8"), right.encode("utf-8"))


def get_current_actor(
    x_user_role: str | None = Header(default=None, alias="X-User-Role"),
    x_auth_token: str | None = Header(default=None, alias="X-Auth-Token"),
    x_user_id: str | None = Header(default=None, alias="X-User-Id"),
    settings: Settings = Depends(get_settings),
) -> ActorContext:
    """
    严格 AND 绑定校验：
    - X-User-Role 必须为 operator 或 approver
    - X-Auth-Token 必须与声明的角色一一匹配（禁止 operator 令牌搭配 approver 角色绕过）
    - X-User-Id 必须存在且格式合法，用于服务端强制写入审计字段
    """
    if not x_user_role or not x_auth_token:
        raise AppException(
            code="AUTH_REQUIRED",
            message="缺少身份认证请求头（需提供 X-User-Role 与 X-Auth-Token）",
            status_code=401,
        )

    role = x_user_role.strip().lower()
    token = x_auth_token.strip()

    if role not in ("operator", "approver"):
        raise AppException(
            code="INVALID_ROLE",
            message="无效的操作角色，仅支持 operator 或 approver",
            status_code=403,
        )

    expected_token = (
        settings.demo_approver_token if role == "approver" else settings.demo_operator_token
    )
    if not _safe_equals(token, expected_token):
        raise AppException(
            code="INVALID_AUTH_TOKEN",
            message="身份令牌与声明角色不匹配，拒绝访问",
            status_code=403,
        )

    user_id = (x_user_id or "").strip()
    if not user_id or not _USER_ID_PATTERN.match(user_id):
        raise AppException(
            code="INVALID_USER_ID",
            message="缺少合法的操作人标识（X-User-Id 需为 2~64 位字母、数字或 _.-:）",
            status_code=401,
        )

    return ActorContext(user_id=user_id, role=role)  # type: ignore[arg-type]


def require_approver(actor: ActorContext = Depends(get_current_actor)) -> ActorContext:
    """审批硬边界：仅允许通过令牌强绑定校验的 approver 角色执行批准或驳回。"""
    if actor.role != "approver":
        raise AppException(
            code="APPROVER_ROLE_REQUIRED",
            message="当前身份无审批权限，请切换为审批主管（approver）后操作",
            status_code=403,
        )
    return actor


def mask_customer_name(name: str) -> str:
    cleaned = name.strip()
    if not cleaned:
        return "***"
    if len(cleaned) == 1:
        return "*"
    if len(cleaned) == 2:
        return f"{cleaned[0]}*"
    return f"{cleaned[0]}{'*' * (len(cleaned) - 2)}{cleaned[-1]}"


def mask_tracking_no(tracking_no: str) -> str:
    cleaned = tracking_no.strip()
    if len(cleaned) <= 8:
        return f"{cleaned[:2]}****" if len(cleaned) > 2 else "****"
    return f"{cleaned[:4]}****{cleaned[-4:]}"


def redact_sensitive_data(data: Any) -> Any:
    """
    递归脱敏：
    1. 键名包含 key/token/secret/authorization/password/credential 时全部替换为 [REDACTED]
    2. customer_name 做姓名掩码
    3. tracking_no 保留前 4 后 4 位
    4. 字符串中形如 sk-xxx / Bearer xxx 的凭据自动替换
    """
    if isinstance(data, dict):
        sanitized: dict[str, Any] = {}
        for k, v in data.items():
            key_lower = str(k).lower()
            if any(tok in key_lower for tok in _SENSITIVE_KEY_TOKENS):
                sanitized[k] = "[REDACTED]"
            elif key_lower == "customer_name" and isinstance(v, str):
                sanitized[k] = mask_customer_name(v)
            elif key_lower == "tracking_no" and isinstance(v, str):
                sanitized[k] = mask_tracking_no(v)
            else:
                sanitized[k] = redact_sensitive_data(v)
        return sanitized
    if isinstance(data, list):
        return [redact_sensitive_data(item) for item in data]
    if isinstance(data, str):
        text = re.sub(r"(?i)bearer\s+[A-Za-z0-9._\-]+", "Bearer [REDACTED]", data)
        text = re.sub(r"\bsk-[A-Za-z0-9_\-]{8,}\b", "[REDACTED_KEY]", text)
        return text
    return data
