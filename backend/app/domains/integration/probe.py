"""受控 HTTPS 探针。校验证书，不跟随重定向，不读取代理环境变量。"""

from __future__ import annotations

import socket
import ssl
from dataclasses import dataclass

from app.domains.integration.policy import Endpoint


@dataclass(frozen=True)
class ProbeResponse:
    status: int | None
    body: bytes
    error_code: str | None
    ambiguous: bool


class Probe:
    def request(
        self,
        endpoint: Endpoint,
        method: str,
        path: str,
        *,
        ca_file: str | None,
        timeout: float,
        body: bytes | None = None,
        content_type: str | None = None,
    ) -> ProbeResponse:
        raise NotImplementedError


class RealTlsProbe(Probe):
    def request(
        self,
        endpoint: Endpoint,
        method: str,
        path: str,
        *,
        ca_file: str | None,
        timeout: float,
        body: bytes | None = None,
        content_type: str | None = None,
    ) -> ProbeResponse:
        if endpoint.url.startswith("http://"):
            return ProbeResponse(None, b"", "ENDPOINT_REJECTED", False)
        context = ssl.create_default_context(cafile=ca_file or None)
        context.check_hostname = True
        context.verify_mode = ssl.CERT_REQUIRED
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        sent = False
        raw: socket.socket | None = None
        try:
            raw = socket.create_connection((endpoint.pinned_ip, endpoint.port), timeout=timeout)
            ssock = context.wrap_socket(raw, server_hostname=endpoint.host)
            raw = ssock
            payload = _request_bytes(method, path, endpoint, body=body, content_type=content_type)
            ssock.sendall(payload)
            sent = True
            ssock.settimeout(timeout)
            status, body, location = _read_response(ssock)
            if location or (status is not None and 300 <= status < 400):
                return ProbeResponse(status, body, "REDIRECT_REJECTED", False)
            return ProbeResponse(status, body, None, False)
        except ssl.SSLError:
            return ProbeResponse(None, b"", "TLS_VERIFY_FAILED", False)
        except TimeoutError:
            return ProbeResponse(None, b"", "UPSTREAM_TIMEOUT", sent)
        except OSError:
            return ProbeResponse(None, b"", "UPSTREAM_ERROR", sent)
        finally:
            if raw is not None:
                raw.close()


def _request_bytes(
    method: str,
    path: str,
    endpoint: Endpoint,
    *,
    body: bytes | None = None,
    content_type: str | None = None,
) -> bytes:
    target = path if path.startswith("/") else f"/{path}"
    host = endpoint.host if ":" not in endpoint.host else f"[{endpoint.host}]"
    lines = [
        f"{method} {target} HTTP/1.1",
        f"Host: {host}:{endpoint.port}",
        "User-Agent: opspulse-prom-adapter",
        "Accept: application/json, */*",
        "Connection: close",
    ]
    if body:
        lines.append(f"Content-Type: {content_type or 'application/json'}")
        lines.append(f"Content-Length: {len(body)}")
    lines.append("")
    lines.append("")
    head = "\r\n".join(lines).encode("ascii")
    return head + (body or b"")


def _read_response(sock: ssl.SSLSocket) -> tuple[int, bytes, str | None]:
    data = bytearray()
    while len(data) < 2_000_000:
        piece = sock.recv(8192)
        if not piece:
            break
        data.extend(piece)
    header_blob, _, rest = bytes(data).partition(b"\r\n\r\n")
    lines = header_blob.decode("iso-8859-1", errors="replace").split("\r\n")
    status = int(lines[0].split(" ", 2)[1])
    headers: dict[str, str] = {}
    for line in lines[1:]:
        if ":" not in line:
            continue
        name, value = line.split(":", 1)
        headers[name.strip().lower()] = value.strip()
    if "chunked" in headers.get("transfer-encoding", ""):
        body = _decode_chunks(rest)
    elif "content-length" in headers:
        length = int(headers.get("content-length", "0") or "0")
        body = rest[:length]
    else:
        body = rest
    if len(body) > 1_000_000:
        body = body[:1_000_000]
    return status, body, headers.get("location")


def _decode_chunks(raw: bytes) -> bytes:
    body = bytearray()
    view = raw
    while view:
        line, sep, rest = view.partition(b"\r\n")
        if sep == b"":
            break
        size_text = line.split(b";", 1)[0].strip()
        try:
            size = int(size_text, 16)
        except ValueError:
            break
        if size == 0:
            break
        body.extend(rest[:size])
        view = rest[size:]
        if view.startswith(b"\r\n"):
            view = view[2:]
        if len(body) > 1_000_000:
            break
    return bytes(body)
