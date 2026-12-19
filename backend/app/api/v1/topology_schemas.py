"""拓扑接口模型。未知字段拒绝。"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import Field

from app.api.models import ApiModel

Health = Literal["NORMAL", "WARNING", "CRITICAL", "UNKNOWN"]


class TopologyCreate(ApiModel):
    scope_id: UUID
    name: str = Field(min_length=1, max_length=128)


class TopologyRename(ApiModel):
    name: str = Field(min_length=1, max_length=128)


class NodeCreate(ApiModel):
    name: str = Field(min_length=1, max_length=256)
    type: str = Field(default="service", min_length=1, max_length=64)
    layout: dict[str, Any] | None = None


class NodePatch(ApiModel):
    name: str | None = Field(default=None, min_length=1, max_length=256)
    type: str | None = Field(default=None, min_length=1, max_length=64)
    layout: dict[str, Any] | None = None


class EdgeCreate(ApiModel):
    from_node_id: UUID
    to_node_id: UUID


class EdgePatch(ApiModel):
    from_node_id: UUID
    to_node_id: UUID


class BindRequest(ApiModel):
    resource_ids: list[UUID] = Field(default_factory=list, max_length=100)


class TopologySummary(ApiModel):
    id: UUID
    scope_id: UUID
    name: str
    version: int


class TopologyPage(ApiModel):
    items: list[TopologySummary]
    total: int
    page: int
    page_size: int


class TopologyNode(ApiModel):
    id: UUID
    name: str
    type: str
    health: Health
    layout: dict[str, Any] | None
    resource_ids: list[UUID]
    resource_names: list[str]
    version: int


class TopologyEdge(ApiModel):
    id: UUID
    from_node_id: UUID
    to_node_id: UUID
    affected: bool
    version: int


class Topology(ApiModel):
    id: UUID
    scope_id: UUID
    name: str
    version: int
    as_of: datetime
    nodes: list[TopologyNode]
    edges: list[TopologyEdge]


class TopologyNodePlain(ApiModel):
    id: UUID
    name: str
    type: str
    layout: dict[str, Any] | None
    version: int


class TopologyEdgePlain(ApiModel):
    id: UUID
    from_node_id: UUID
    to_node_id: UUID
    version: int


class NodePage(ApiModel):
    items: list[TopologyNodePlain]
    total: int
    page: int
    page_size: int


class EdgePage(ApiModel):
    items: list[TopologyEdgePlain]
    total: int
    page: int
    page_size: int
