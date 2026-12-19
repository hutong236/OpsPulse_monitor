"""飞书渠道适配器（FR-NOTIFY-06）。webhook 形态校验与错误分类；真实外发待供应商审批。"""

from __future__ import annotations

import re
from typing import Any

from app.domains.notification.adapters.base import (
    ADAPTERS,
    ChannelAdapter,
    DeliveryOutcome,
    DeliveryResult,
    ValidationResult,
)

# 飞书自定义机器人 webhook 形态；URL 内嵌 token，属秘密引用，不得明文落日志/审计。
_WEBHOOK_PATTERN = re.compile(r"^https://open\.feishu\.cn/open-apis/bot/v2/hook/[0-9a-f-]{36}$")
# 分类候选（合成/沙箱注入响应的 code 字段）：0 受理；限流/重试类可重试；
# 凭据/参数类永久失败；其余（含超时无响应）一律 AMBIGUOUS。
_RETRY_CODES = {9499, 230020}
_PERMANENT_CODES = {19021, 230001, 230013}


class FeishuAdapter(ChannelAdapter):
    kind = "FEISHU"

    def validate(self, config_ref: str) -> ValidationResult:
        if _WEBHOOK_PATTERN.match(config_ref or ""):
            return ValidationResult(ok=True)
        return ValidationResult(ok=False, reason="invalid_webhook_shape")

    def send(
        self,
        *,
        title: str,
        recipient_ref: str,
        provider_key: str,
        sandbox_response: dict[str, Any] | None = None,
    ) -> DeliveryResult:
        if not self.validate(recipient_ref).ok:
            return DeliveryResult(outcome=DeliveryOutcome.PERMANENT_FAILURE)
        if sandbox_response is None:
            # 无沙箱响应即无真实发送授权：歧义处理，不冒充成功也不盲目重试。
            return DeliveryResult(outcome=DeliveryOutcome.AMBIGUOUS)
        return classify_feishu(int(sandbox_response.get("_http_status", 200)), sandbox_response)


def classify_feishu(status_code: int, body: dict[str, Any] | None) -> DeliveryResult:
    """供应商响应 → 四类结果。code 0 受理；限流类附 retry_after；其余歧义优先。"""
    if body is None or status_code == 0:
        return DeliveryResult(outcome=DeliveryOutcome.AMBIGUOUS)
    code = body.get("code")
    if not isinstance(code, int):
        return DeliveryResult(outcome=DeliveryOutcome.AMBIGUOUS)
    if code == 0 and status_code == 200:
        return DeliveryResult(outcome=DeliveryOutcome.ACCEPTED)
    if code in _RETRY_CODES:
        return DeliveryResult(
            outcome=DeliveryOutcome.RETRYABLE_NOT_ACCEPTED,
            retry_after=30,
        )
    if code in _PERMANENT_CODES:
        return DeliveryResult(outcome=DeliveryOutcome.PERMANENT_FAILURE)
    return DeliveryResult(outcome=DeliveryOutcome.AMBIGUOUS)


ADAPTERS["FEISHU"] = FeishuAdapter()
