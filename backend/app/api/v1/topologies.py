"""拓扑图、节点、边与绑定路由。topology.read/manage 成对校验默认拒绝。"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Header, Query, Request

from app.api.deps import current_engine, request_uuid, require_user
from app.api.preconditions import parse_if_match
from app.api.v1.schemas import ErrorBody
from app.api.v1.topology_schemas import (
    BindRequest,
    EdgeCreate,
    EdgePage,
    EdgePatch,
    NodeCreate,
    NodePage,
    NodePatch,
    Topology,
    TopologyCreate,
    TopologyEdge,
    TopologyNode,
    TopologyPage,
    TopologyRename,
)
from app.domains.topology import graphs

router = APIRouter(prefix="/topologies", tags=["topologies"])
_ERRORS = {
    401: {"model": ErrorBody},
    403: {"model": ErrorBody},
    404: {"model": ErrorBody},
    409: {"model": ErrorBody},
    422: {"model": ErrorBody},
    428: {"model": ErrorBody},
}


@router.get("", response_model=TopologyPage, operation_id="topology_list", responses=_ERRORS)
def list_topologies(
    request: Request,
    scope_id: UUID = Query(),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> Any:
    caller = require_user(request, write=False)
    return graphs.list_graphs(
        current_engine(request),
        caller,
        scope_id=scope_id,
        page=page,
        page_size=page_size,
        request_id=request_uuid(request),
    )


@router.post(
    "", response_model=Topology, status_code=201, operation_id="topology_create", responses=_ERRORS
)
def create_topology(request: Request, body: TopologyCreate) -> Any:
    caller = require_user(request, write=True)
    return graphs.create_graph(
        current_engine(request),
        caller,
        scope_id=body.scope_id,
        name=body.name,
        request_id=request_uuid(request),
    )


@router.get("/{graph_id}", response_model=Topology, operation_id="topology_get", responses=_ERRORS)
def get_topology(request: Request, graph_id: UUID) -> Any:
    caller = require_user(request, write=False)
    return graphs.get_graph(current_engine(request), caller, graph_id, request_uuid(request))


@router.patch(
    "/{graph_id}", response_model=Topology, operation_id="topology_update", responses=_ERRORS
)
def patch_topology(
    request: Request,
    graph_id: UUID,
    body: TopologyRename,
    if_match: str | None = Header(default=None, alias="If-Match"),
) -> Any:
    caller = require_user(request, write=True)
    return graphs.patch_graph(
        current_engine(request),
        caller,
        graph_id,
        parse_if_match(if_match),
        body.name,
        request_id=request_uuid(request),
    )


@router.delete("/{graph_id}", status_code=204, operation_id="topology_delete", responses=_ERRORS)
def delete_topology(
    request: Request,
    graph_id: UUID,
    if_match: str | None = Header(default=None, alias="If-Match"),
) -> None:
    caller = require_user(request, write=True)
    graphs.delete_graph(
        current_engine(request),
        caller,
        graph_id,
        parse_if_match(if_match),
        request_id=request_uuid(request),
    )


@router.get(
    "/{graph_id}/nodes",
    response_model=NodePage,
    operation_id="topology_node_list",
    responses=_ERRORS,
)
def list_topology_nodes(
    request: Request,
    graph_id: UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> Any:
    caller = require_user(request, write=False)
    return graphs.list_nodes(
        current_engine(request),
        caller,
        graph_id,
        page=page,
        page_size=page_size,
        request_id=request_uuid(request),
    )


@router.post(
    "/{graph_id}/nodes",
    response_model=TopologyNode,
    status_code=201,
    operation_id="topology_node_create",
    responses=_ERRORS,
)
def create_topology_node(request: Request, graph_id: UUID, body: NodeCreate) -> Any:
    caller = require_user(request, write=True)
    return graphs.create_node(
        current_engine(request),
        caller,
        graph_id,
        name=body.name,
        type_name=body.type,
        layout=body.layout,
        request_id=request_uuid(request),
    )


@router.patch(
    "/{graph_id}/nodes/{node_id}",
    response_model=TopologyNode,
    operation_id="topology_node_update",
    responses=_ERRORS,
)
def patch_topology_node(
    request: Request,
    graph_id: UUID,
    node_id: UUID,
    body: NodePatch,
    if_match: str | None = Header(default=None, alias="If-Match"),
) -> Any:
    caller = require_user(request, write=True)
    return graphs.patch_node(
        current_engine(request),
        caller,
        graph_id,
        node_id,
        parse_if_match(if_match),
        name=body.name,
        type_name=body.type,
        layout=body.layout,
        request_id=request_uuid(request),
    )


@router.delete(
    "/{graph_id}/nodes/{node_id}",
    status_code=204,
    operation_id="topology_node_delete",
    responses=_ERRORS,
)
def delete_topology_node(
    request: Request,
    graph_id: UUID,
    node_id: UUID,
    if_match: str | None = Header(default=None, alias="If-Match"),
) -> None:
    caller = require_user(request, write=True)
    graphs.delete_node(
        current_engine(request),
        caller,
        graph_id,
        node_id,
        parse_if_match(if_match),
        request_id=request_uuid(request),
    )


@router.get(
    "/{graph_id}/edges",
    response_model=EdgePage,
    operation_id="topology_edge_list",
    responses=_ERRORS,
)
def list_topology_edges(
    request: Request,
    graph_id: UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=100, ge=1, le=100),
) -> Any:
    caller = require_user(request, write=False)
    return graphs.list_edges(
        current_engine(request),
        caller,
        graph_id,
        page=page,
        page_size=page_size,
        request_id=request_uuid(request),
    )


@router.post(
    "/{graph_id}/edges",
    response_model=TopologyEdge,
    status_code=201,
    operation_id="topology_edge_create",
    responses=_ERRORS,
)
def create_topology_edge(request: Request, graph_id: UUID, body: EdgeCreate) -> Any:
    caller = require_user(request, write=True)
    return graphs.create_edge(
        current_engine(request),
        caller,
        graph_id,
        from_node_id=body.from_node_id,
        to_node_id=body.to_node_id,
        request_id=request_uuid(request),
    )


@router.patch(
    "/{graph_id}/edges/{edge_id}",
    response_model=TopologyEdge,
    operation_id="topology_edge_update",
    responses=_ERRORS,
)
def patch_topology_edge(
    request: Request,
    graph_id: UUID,
    edge_id: UUID,
    body: EdgePatch,
    if_match: str | None = Header(default=None, alias="If-Match"),
) -> Any:
    caller = require_user(request, write=True)
    return graphs.patch_edge(
        current_engine(request),
        caller,
        graph_id,
        edge_id,
        parse_if_match(if_match),
        from_node_id=body.from_node_id,
        to_node_id=body.to_node_id,
        request_id=request_uuid(request),
    )


@router.delete(
    "/{graph_id}/edges/{edge_id}",
    status_code=204,
    operation_id="topology_edge_delete",
    responses=_ERRORS,
)
def delete_topology_edge(
    request: Request,
    graph_id: UUID,
    edge_id: UUID,
    if_match: str | None = Header(default=None, alias="If-Match"),
) -> None:
    caller = require_user(request, write=True)
    graphs.delete_edge(
        current_engine(request),
        caller,
        graph_id,
        edge_id,
        parse_if_match(if_match),
        request_id=request_uuid(request),
    )


@router.put(
    "/{graph_id}/nodes/{node_id}/resources",
    response_model=TopologyNode,
    operation_id="topology_node_bind",
    responses=_ERRORS,
)
def bind_topology_node_resources(
    request: Request,
    graph_id: UUID,
    node_id: UUID,
    body: BindRequest,
) -> Any:
    caller = require_user(request, write=True)
    return graphs.put_bindings(
        current_engine(request),
        caller,
        graph_id,
        node_id,
        body.resource_ids,
        request_id=request_uuid(request),
    )
