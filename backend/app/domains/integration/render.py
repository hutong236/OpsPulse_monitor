"""渲染最小 Prometheus scrape 配置。规则文件不属于本修订。"""

from __future__ import annotations

import hashlib
from typing import Any


def render_scrape_config(
    *,
    logical_source_id: str,
    scrape_interval_seconds: int,
    targets: list[dict[str, Any]],
) -> tuple[bytes, str, str]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for target in targets:
        grouped.setdefault(str(target["job"]), []).append(target)
    scrape_lines = ["scrape_configs:"]
    if not grouped:
        scrape_lines.append("  []")
    for job, items in grouped.items():
        scrape_lines.extend(
            [
                f"  - job_name: {job}",
                "    metrics_path: /metrics",
                "    scheme: http",
                "    static_configs:",
            ]
        )
        for item in items:
            scrape_lines.extend(
                [
                    "      - targets:",
                    f"          - {item['instance']}",
                    "        labels:",
                    f"          platform_target_id: {item['target_id']}",
                    f"          platform_mapping_id: {item['mapping_id']}",
                    f"          platform_map_label: {item['map_label']}",
                    f"          platform_instance: {item['instance']}",
                ]
            )
    canonical = "\n".join(
        [
            "global:",
            f"  scrape_interval: {int(scrape_interval_seconds)}s",
            "  external_labels:",
            f"    platform_source_id: {logical_source_id}",
            *scrape_lines,
        ]
    )
    marker = hashlib.sha256((canonical + "\n").encode("utf-8")).hexdigest()
    content = "\n".join(
        [
            f"# opspulse-artifact:{marker}",
            "global:",
            f"  scrape_interval: {int(scrape_interval_seconds)}s",
            "  external_labels:",
            f"    platform_source_id: {logical_source_id}",
            f"    platform_config_sha: {marker}",
            *scrape_lines,
            "",
        ]
    )
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    return content.encode("utf-8"), digest, marker
