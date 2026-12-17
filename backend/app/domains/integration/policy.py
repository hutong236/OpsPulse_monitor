"""控制面地址与 scrape 目标的白名单。默认拒绝。"""

from __future__ import annotations

import ipaddress
import socket
from dataclasses import dataclass
from urllib.parse import urlsplit

from app.core.failures import AppError

_METADATA_V6 = ipaddress.ip_address("fd00:ec2::254")


@dataclass(frozen=True)
class Endpoint:
    url: str
    host: str
    port: int
    pinned_ip: str


def parse_allowlist(raw: str) -> frozenset[tuple[str, int]]:
    found: set[tuple[str, int]] = set()
    for part in raw.split(","):
        item = part.strip()
        if not item:
            continue
        host, port = _split_host_port(item, "allowlist")
        found.add((host, port))
    return frozenset(found)


def parse_cidrs(raw: str) -> tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]:
    networks = []
    for part in raw.split(","):
        item = part.strip()
        if not item:
            continue
        try:
            networks.append(ipaddress.ip_network(item, strict=False))
        except ValueError as exc:
            raise AppError(
                422,
                "VALIDATION_ERROR",
                details={"errors": [{"field": "allow_cidrs", "reason": "invalid"}]},
            ) from exc
    return tuple(networks)


def authorize_endpoint(
    url: str,
    *,
    allowlist: frozenset[tuple[str, int]],
    cidrs: tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...],
) -> Endpoint:
    cleaned = url.strip()
    parts = urlsplit(cleaned)
    if parts.scheme != "https":
        raise _endpoint("scheme")
    if parts.username or parts.password or parts.query or parts.fragment:
        raise _endpoint("url")
    if parts.path not in {"", "/"}:
        raise _endpoint("path")
    host = parts.hostname
    if host is None or host == "":
        raise _endpoint("host")
    port = 443 if parts.port is None else parts.port
    if (host, port) not in allowlist:
        raise _endpoint("allowlist")
    pinned = _pin_host(host, cidrs)
    return Endpoint(url=_origin(host, port), host=host, port=port, pinned_ip=pinned)


def authorize_instance(
    instance: str,
    *,
    cidrs: tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...],
) -> str:
    cleaned = instance.strip()
    if cleaned.count(":") != 1:
        raise _target("instance")
    host, port_text = cleaned.split(":", 1)
    if host == "" or not port_text.isdigit():
        raise _target("instance")
    port = int(port_text)
    if port < 1 or port > 65535:
        raise _target("instance")
    _pin_host(host, cidrs)
    return f"{host}:{port}"


def _pin_host(
    host: str,
    cidrs: tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...],
) -> str:
    literal = _literal_ip(host)
    if literal is not None:
        addresses = [literal]
    else:
        try:
            infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
        except socket.gaierror as exc:
            raise _endpoint("dns") from exc
        addresses = []
        for info in infos:
            raw = info[4][0]
            ip = _literal_ip(raw.split("%", 1)[0])
            if ip is None:
                raise _endpoint("dns")
            addresses.append(ip)
        if not addresses:
            raise _endpoint("dns")
    for ip in addresses:
        if not _address_allowed(ip, cidrs):
            raise _endpoint("address")
    return str(addresses[0])


def _address_allowed(
    ip: ipaddress.IPv4Address | ipaddress.IPv6Address,
    cidrs: tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...],
) -> bool:
    mapped = getattr(ip, "ipv4_mapped", None)
    if mapped is not None:
        ip = mapped
    if (
        ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_unspecified
        or ip.is_reserved
        or ip == _METADATA_V6
        or str(ip) == "169.254.169.254"
    ):
        return False
    return any(ip in network for network in cidrs)


def _literal_ip(value: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        return ipaddress.ip_address(value)
    except ValueError:
        return None


def _split_host_port(value: str, field: str) -> tuple[str, int]:
    if value.startswith("["):
        end = value.find("]")
        if end < 0 or not value[end:].startswith("]:"):
            raise _invalid(field)
        host = value[1:end]
        port_text = value[end + 2 :]
    else:
        if value.count(":") != 1:
            raise _invalid(field)
        host, port_text = value.split(":", 1)
    if host == "" or not port_text.isdigit():
        raise _invalid(field)
    port = int(port_text)
    if port < 1 or port > 65535:
        raise _invalid(field)
    return host, port


def _origin(host: str, port: int) -> str:
    if ":" in host:
        return f"https://[{host}]:{port}"
    return f"https://{host}:{port}"


def _endpoint(reason: str) -> AppError:
    return AppError(
        422,
        "ENDPOINT_REJECTED",
        details={"errors": [{"field": "query_endpoint", "reason": reason}]},
    )


def _target(reason: str) -> AppError:
    return AppError(
        422,
        "ENDPOINT_REJECTED",
        details={"errors": [{"field": "instance", "reason": reason}]},
    )


def _invalid(field: str) -> AppError:
    return AppError(
        422,
        "VALIDATION_ERROR",
        details={"errors": [{"field": field, "reason": "invalid"}]},
    )
