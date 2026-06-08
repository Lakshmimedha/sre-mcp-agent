from __future__ import annotations

import contextlib
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.server import TransportSecuritySettings
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route


TIMEOUT = 30.0
WRITE_TOKENS = ("delete", "insert", "update", "patch", "create", "drop", "alter", "replace", "apply")


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def _bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _csv(name: str) -> tuple[str, ...]:
    value = os.getenv(name, "")
    return tuple(item.strip() for item in value.split(",") if item.strip())


def _bounded_window(lookback_minutes: int) -> tuple[str, str]:
    max_lookback = max(1, int(_env("OBS_MAX_LOOKBACK_MINUTES", "240")))
    bounded = max(1, min(lookback_minutes, max_lookback))
    end = datetime.now(UTC)
    start = end - timedelta(minutes=bounded)
    return start.isoformat(), end.isoformat()


def _ensure_safe_query(value: str) -> None:
    lowered = value.lower()
    if any(token in lowered for token in WRITE_TOKENS):
        raise ValueError("query contains mutating language")
    if any(token in lowered for token in ("kubectl", "curl", "wget", "exec", "system(")):
        raise ValueError("query appears to request command execution")


def _ensure_namespace_allowed(namespace: str) -> None:
    allowed = _csv("OBS_ALLOWED_NAMESPACES")
    if allowed and namespace not in allowed:
        raise ValueError(f"namespace '{namespace}' is outside allowed scope")


def _clamp_limit(limit: int) -> int:
    max_results = max(1, int(_env("OBS_MAX_RESULTS", "100")))
    return max(1, min(limit, max_results))


class Backend:
    def __init__(
        self,
        base_url: str,
        *,
        bearer_token: str | None = None,
        verify: bool | str = True,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.bearer_token = bearer_token
        self.verify = verify

    async def get_json(self, path: str, *, params: dict[str, Any] | None = None) -> Any:
        headers = {"Accept": "application/json"}
        if self.bearer_token:
            headers["Authorization"] = f"Bearer {self.bearer_token}"
        async with httpx.AsyncClient(timeout=TIMEOUT, verify=self.verify, headers=headers) as client:
            response = await client.get(f"{self.base_url}{path}", params=params)
            response.raise_for_status()
            return response.json()


class KubeBackend:
    def __init__(self) -> None:
        token_path = Path("/var/run/secrets/kubernetes.io/serviceaccount/token")
        ca_path = Path("/var/run/secrets/kubernetes.io/serviceaccount/ca.crt")
        self.backend = Backend(
            _env("KUBERNETES_API_URL", "https://kubernetes.default.svc"),
            bearer_token=token_path.read_text().strip() if token_path.exists() else None,
            verify=str(ca_path) if ca_path.exists() else _bool("OBS_VERIFY_TLS", True),
        )

    async def get_json(self, path: str, *, params: dict[str, Any] | None = None) -> Any:
        return await self.backend.get_json(path, params=params)


PROMETHEUS = Backend(_env("PROMETHEUS_BASE_URL", "http://kube-prometheus-stack-prometheus.monitoring.svc:9090"))
LOKI = Backend(_env("LOKI_BASE_URL", "http://loki-read.loki.svc:3100"))
TEMPO = Backend(_env("TEMPO_BASE_URL", "http://grafana-tempo-query-frontend.tempo.svc:3100"))
ALERTMANAGER = Backend(_env("ALERTMANAGER_BASE_URL", "http://kube-prometheus-stack-alertmanager.monitoring.svc:9093"))
KUBE = KubeBackend()

PROMETHEUS_PREFIX = _env("PROMETHEUS_PATH_PREFIX", "/prometheus")
ALERTMANAGER_PREFIX = _env("ALERTMANAGER_PATH_PREFIX", "/alertmanager")


mcp = FastMCP(
    "PLR Observability ReadOnly MCP",
    stateless_http=True,
    json_response=True,
    streamable_http_path="/",
    host="0.0.0.0",
    transport_security=TransportSecuritySettings(
        allowed_hosts=[
            "plr-readonly-mcp.monitoring.svc",
            "plr-readonly-mcp.monitoring.svc:8000",
            "plr-readonly-mcp",
            "plr-readonly-mcp:8000",
            "localhost",
            "localhost:8000",
            "127.0.0.1",
            "127.0.0.1:8000",
        ]
    ),
)


@mcp.tool()
async def query_prometheus(query: str, lookback_minutes: int = 30, step: str = "60s") -> dict[str, Any]:
    """Run a bounded read-only PromQL range query against the PLR monitoring Prometheus."""
    _ensure_safe_query(query)
    start, end = _bounded_window(lookback_minutes)
    return await PROMETHEUS.get_json(
        f"{PROMETHEUS_PREFIX}/api/v1/query_range",
        params={"query": query, "start": start, "end": end, "step": step},
    )


@mcp.tool()
async def get_loki_logs(
    selector: str,
    namespace: str | None = None,
    search: str | None = None,
    level: str | None = None,
    lines: int = 100,
    lookback_minutes: int = 30,
) -> dict[str, Any]:
    """Fetch recent Loki logs using a LogQL selector with optional namespace, level, and text filter."""
    _ensure_safe_query(selector)
    parts = [selector.strip()]
    if namespace:
        _ensure_namespace_allowed(namespace)
        if selector.strip().startswith("{") and selector.strip().endswith("}"):
            inner = selector.strip()[1:-1].strip()
            prefix = f'{inner}, ' if inner else ""
            parts = [f'{{{prefix}namespace="{namespace}"}}']
    if level:
        _ensure_safe_query(level)
        parts.append(f'|= "{level}"')
    if search:
        _ensure_safe_query(search)
        parts.append(f'|= "{search}"')
    query = " ".join(parts)
    start, end = _bounded_window(lookback_minutes)
    return await LOKI.get_json(
        "/loki/api/v1/query_range",
        params={
            "query": query,
            "start": start,
            "end": end,
            "limit": _clamp_limit(lines),
            "direction": "backward",
        },
    )


@mcp.tool()
async def get_kubernetes_pods(namespace: str, limit: int = 50) -> dict[str, Any]:
    """List pods in a namespace using the in-cluster Kubernetes API."""
    _ensure_namespace_allowed(namespace)
    return await KUBE.get_json(f"/api/v1/namespaces/{namespace}/pods", params={"limit": _clamp_limit(limit)})


@mcp.tool()
async def get_kubernetes_events(namespace: str, limit: int = 50) -> dict[str, Any]:
    """List recent events in a namespace."""
    _ensure_namespace_allowed(namespace)
    return await KUBE.get_json(
        "/api/v1/events",
        params={
            "fieldSelector": f"metadata.namespace={namespace}",
            "limit": _clamp_limit(limit),
        },
    )


@mcp.tool()
async def describe_kubernetes_pod(namespace: str, pod_name: str) -> dict[str, Any]:
    """Return pod details and matching pod events without executing kubectl inside the container."""
    _ensure_namespace_allowed(namespace)
    pod = await KUBE.get_json(f"/api/v1/namespaces/{namespace}/pods/{pod_name}")
    events = await KUBE.get_json(
        "/api/v1/events",
        params={
            "fieldSelector": ",".join(
                [
                    f"metadata.namespace={namespace}",
                    f"involvedObject.kind=Pod",
                    f"involvedObject.name={pod_name}",
                ]
            ),
            "limit": _clamp_limit(100),
        },
    )
    return {"pod": pod, "events": events.get("items", [])}


@mcp.tool()
async def get_alertmanager_alerts(filter_text: str | None = None) -> Any:
    """Fetch active alerts from Alertmanager."""
    params: dict[str, Any] = {"active": "true", "silenced": "false", "inhibited": "false"}
    if filter_text:
        _ensure_safe_query(filter_text)
        params["filter"] = filter_text
    return await ALERTMANAGER.get_json(f"{ALERTMANAGER_PREFIX}/api/v2/alerts", params=params)


@mcp.tool()
async def get_tempo_traces(query: str, lookback_minutes: int = 30, limit: int = 20) -> dict[str, Any]:
    """Search Tempo traces for a service or text query."""
    _ensure_safe_query(query)
    start, end = _bounded_window(lookback_minutes)
    return await TEMPO.get_json(
        "/api/search",
        params={"q": query, "start": start, "end": end, "limit": _clamp_limit(limit)},
    )


async def healthz(_request) -> JSONResponse:
    return JSONResponse({"ok": True, "server": "plr-observability-readonly-mcp"})


@contextlib.asynccontextmanager
async def lifespan(_app: Starlette):
    async with mcp.session_manager.run():
        yield


app = Starlette(
    routes=[
        Route("/healthz", healthz),
        Mount("/mcp", app=mcp.streamable_http_app()),
    ],
    lifespan=lifespan,
)
