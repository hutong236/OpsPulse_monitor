"""基于规则模板的确定性排查建议（FR-EVT-03）。

本模块仅提供标准化排查步骤，绝不做归因判断，且输出严禁包含禁用词。
"""

from __future__ import annotations

from typing import Any

_DISCLAIMER = "以下为基于告警标签与状态规则模板生成的确定性排查建议，供值班人员按步骤核查参考。"


def build_suggestions(
    event: dict[str, Any],
    labels: dict[str, str],
    annotations: dict[str, str],
) -> tuple[list[dict[str, Any]], str]:
    items: list[dict[str, Any]] = []
    alertname = str(event.get("alertname") or labels.get("alertname") or "").lower()
    summary = str(annotations.get("summary") or "").lower()
    haystack = f"{alertname} {summary}"

    if any(k in haystack for k in ("cpu", "load")):
        items.append(
            {
                "code": "CHECK_CPU_UTILIZATION",
                "category": "compute",
                "title": "核查 CPU 与负载占用",
                "steps": [
                    "查看该资源最近 15 分钟 CPU 使用率趋势及单核峰值。",
                    "登录目标主机或查看进程监控，确认高占用进程及近期发布记录。",
                    "核对业务流量变化与限流/扩缩容策略是否触发。",
                ],
            }
        )
    if any(k in haystack for k in ("mem", "memory", "oom")):
        items.append(
            {
                "code": "CHECK_MEMORY_PRESSURE",
                "category": "memory",
                "title": "核查内存占用与回收情况",
                "steps": [
                    "查看可用内存、缓存占用及 Swap 使用趋势。",
                    "检查应用堆内存/GC 日志及内核 OOM 记录。",
                    "确认近期是否存在配置变更或批量任务并发增长。",
                ],
            }
        )
    if any(k in haystack for k in ("disk", "filesystem", "inode", "storage")):
        items.append(
            {
                "code": "CHECK_DISK_CAPACITY",
                "category": "storage",
                "title": "核查磁盘容量与 I/O 状况",
                "steps": [
                    "确认告警挂载点的剩余空间、inode 使用率与增长速率。",
                    "检查日志目录、临时文件及备份归档是否按预期轮转。",
                    "排查是否存在高 I/O 等待或存储链路异常。",
                ],
            }
        )
    if any(k in haystack for k in ("down", "unreachable", "target", "up", "probe")):
        items.append(
            {
                "code": "CHECK_TARGET_AVAILABILITY",
                "category": "availability",
                "title": "核查目标连通性与采集状态",
                "steps": [
                    "核对目标服务进程、端口监听与 exporter 健康端点。",
                    "检查 Prometheus 采集器到目标实例的网络连通性与防火墙策略。",
                    "确认是否存在计划内重启或维护窗口操作。",
                ],
            }
        )

    if not items:
        items.append(
            {
                "code": "CHECK_GENERAL_TRIAGE",
                "category": "general",
                "title": "执行常规值班排查清单",
                "steps": [
                    "核对告警标签、注解摘要及触发时的指标快照。",
                    "检查关联资源最近 30 分钟的变更记录、发布记录与上下游依赖状态。",
                    "确认问题影响范围并在处置备注中记录排查结论。",
                ],
            }
        )

    if bool(event.get("source_still_firing")):
        items.append(
            {
                "code": "VERIFY_ACTIVE_SOURCE",
                "category": "source_status",
                "title": "源端告警仍处于活动触发状态",
                "steps": [
                    "关闭事件不会自动消除源端监控告警，请持续关注源端指标是否恢复正常。",
                    "确认告警源真实发送 resolved 后，再核验资源健康状态是否同步恢复。",
                ],
            }
        )

    if str(event.get("mapping_state") or "") == "PENDING_BIND":
        items.append(
            {
                "code": "CHECK_RESOURCE_BINDING",
                "category": "mapping",
                "title": "核对资源归属映射",
                "steps": [
                    "当前告警尚未绑定到具体资源，请核对监控目标的 job/instance 与资源标签配置。",
                ],
            }
        )

    if int(event.get("repeat_count") or 0) >= 3:
        items.append(
            {
                "code": "CHECK_REPEAT_STABILITY",
                "category": "stability",
                "title": "告警持续重复触发排查",
                "steps": [
                    "该事件已多次重复触发，建议检查阈值配置、抖动周期与依赖服务稳定性。",
                ],
            }
        )

    return items, _DISCLAIMER
