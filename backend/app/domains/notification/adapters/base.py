"""渠道适配器协议与注册表（设计 05 §4）。合成环境不触网；真实外发待供应商审批。"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any


class DeliveryOutcome(StrEnum):
    """设计 05 §4 四类投递结果；UNKNOWN 状态由 finish() 对 AMBIGUOUS 落库。"""

    ACCEPTED = "ACCEPTED"
    RETRYABLE_NOT_ACCEPTED = "RETRYABLE_NOT_ACCEPTED"
    PERMANENT_FAILURE = "PERMANENT_FAILURE"
    AMBIGUOUS = "AMBIGUOUS"


@dataclass(frozen=True)
class DeliveryResult:
    outcome: DeliveryOutcome
    provider_ref: str | None = None  # 脱敏后的供应商回执引用
    retry_after: int | None = None


@dataclass(frozen=True)
class ValidationResult:
    ok: bool
    reason: str | None = None


class ChannelAdapter:
    """渠道适配器基类：validate/send/lookup。子类不得在合成环境发起真实网络调用。"""

    kind = ""

    def validate(self, config_ref: str) -> ValidationResult:  # pragma: no cover - 接口
        raise NotImplementedError

    def send(
        self,
        *,
        title: str,
        recipient_ref: str,
        provider_key: str,
        sandbox_response: dict[str, Any] | None = None,
    ) -> DeliveryResult:  # pragma: no cover - 接口
        """合成环境：sandbox_response 为测试/沙箱注入的供应商响应，不发真实请求。"""
        raise NotImplementedError

    def lookup(self, provider_ref: str, provider_key: str) -> DeliveryResult:
        """无可靠供应商幂等查询：一律 AMBIGUOUS，禁止盲目重发（设计 05 §3）。"""
        return DeliveryResult(outcome=DeliveryOutcome.AMBIGUOUS, provider_ref=None)


ADAPTERS: dict[str, ChannelAdapter] = {}


def adapter_for(kind: str) -> ChannelAdapter | None:
    return ADAPTERS.get(kind)
