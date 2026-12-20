"""DD-05 收件人推断（ADR 登记 §12 批准语义，e41fdb5）。

梯子 FIRST_ONCALL→SECOND_OWNER→MANAGER→APP_OWNER 终点：取第一个存在
合格当值成员的层级（contacts.enabled + users.enabled）；升级阈值与默认
ROUTES 不变。待归档收件人 = resource owner_id，缺省 APP_OWNER，仅站内。
"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection

LADDER = ("FIRST_ONCALL", "SECOND_OWNER", "MANAGER", "APP_OWNER")


def _group_members(conn: Connection, scope_id: UUID, role: str) -> list[UUID]:
    rows = conn.execute(
        text(
            """SELECT g.user_id FROM notification_groups g
            JOIN contacts c ON c.scope_id=g.scope_id AND c.user_id=g.user_id
            JOIN users u ON u.id=g.user_id
            WHERE g.scope_id=:s AND g.role=:r AND c.enabled AND u.enabled
            ORDER BY g.user_id"""
        ),
        {"s": scope_id, "r": role},
    ).scalars()
    return list(rows)


def resolve_default_recipients(conn: Connection, scope_id: UUID) -> tuple[list[UUID], str | None]:
    """值班链梯子推断；返回（收件人, 命中层级）。全空返回空表。"""
    for role in LADDER:
        members = _group_members(conn, scope_id, role)
        if members:
            return members, role
    return [], None


def resolve_original_recipients(conn: Connection, event_id: UUID) -> list[UUID]:
    """恢复通知收件人：该事件 INITIAL 任务的去重收件人集合。"""
    rows = conn.execute(
        text(
            """SELECT DISTINCT recipient_user_id FROM notification_jobs
            WHERE event_id=:e AND stage='INITIAL' ORDER BY recipient_user_id"""
        ),
        {"e": event_id},
    ).scalars()
    return list(rows)


def resolve_archive_recipients(
    conn: Connection, scope_id: UUID, resource_id: UUID | None
) -> list[UUID]:
    """待归档收件人：resource owner_id；缺省回 APP_OWNER 梯子终点。仅站内使用。"""
    if resource_id is not None:
        owner = conn.execute(
            text("SELECT owner_id FROM resources WHERE id=:r"), {"r": resource_id}
        ).scalar_one_or_none()
        if owner is not None:
            enabled = conn.execute(
                text(
                    """SELECT 1 FROM contacts c JOIN users u ON u.id=c.user_id
                    WHERE c.scope_id=:s AND c.user_id=:u AND c.enabled AND u.enabled"""
                ),
                {"s": scope_id, "u": owner},
            ).scalar_one_or_none()
            if enabled is not None:
                return [owner]
    return _group_members(conn, scope_id, "APP_OWNER")
