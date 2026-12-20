"""按 settings 选择配置写入适配器。默认 backend=file，默认行为零变化。"""

from __future__ import annotations

from pathlib import Path

from app.core.config import Settings
from app.core.failures import AppError
from app.domains.integration.adapter import ConfigAdapter, FileAdapter
from app.domains.integration.k8s_adapter import K8sOperatorAdapter


def make_adapter(settings: Settings) -> ConfigAdapter:
    """backend=file → FileAdapter(prom_config_root)；backend=k8s → K8sOperatorAdapter。

    file 分支不重复校验 prom_config_root（调用点保留既有 guard，默认路径行为不变）；
    k8s 分支要求 k8s_api_server 已配置，缺失即受控 503，不猜测 in-cluster 环境。
    """
    if settings.prom_config_backend == "k8s":
        if not settings.k8s_api_server:
            raise AppError(503, "SERVICE_UNAVAILABLE", "未配置 K8s API 地址（k8s_api_server）")
        return K8sOperatorAdapter(
            api_server=settings.k8s_api_server,
            token=settings.k8s_token,
            namespace=settings.k8s_namespace,
        )
    return FileAdapter(Path(settings.prom_config_root))
