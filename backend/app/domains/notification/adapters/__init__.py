"""渠道适配器包（设计 05 §4）：导入即注册各渠道实现。"""

from app.domains.notification.adapters import feishu  # noqa: F401  导入即注册
from app.domains.notification.adapters.base import (
    ADAPTERS,
    ChannelAdapter,
    DeliveryOutcome,
    DeliveryResult,
    ValidationResult,
    adapter_for,
)

__all__ = [
    "ADAPTERS",
    "ChannelAdapter",
    "DeliveryOutcome",
    "DeliveryResult",
    "ValidationResult",
    "adapter_for",
]
