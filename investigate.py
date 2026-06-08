from __future__ import annotations

import argparse
import asyncio
import json
import os
from typing import Any

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


def _default_url() -> str:
    return os.getenv("PLR_MCP_URL", "http://127.0.0.1:8000/mcp")


def _pretty(value: Any) -> str:
    return json.dumps(value, indent=2, sort_keys=True, default=str)


async def _call(session: ClientSession, tool: str, arguments: dict[str, Any]) -> Any:
    result = await session.call_tool(tool, arguments=arguments)
    return [block.model_dump() if hasattr(block, "model_dump") else block for block in result.content]


async def investigate(url: str, namespace: str | None, pod: str | None, service: str | None, alert: str | None, lookback_minutes: int) -> None:
    async with streamable_http_client(url) as (read_stream, write_stream, _):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            tools = await session.list_tools()
            print("# PLR MCP Investigation")
            print(f"- endpoint: {url}")
            print(f"- tools: {', '.join(tool.name for tool in tools.tools)}")

            evidence: dict[str, Any] = {}

            if alert:
                evidence["alerts"] = await _call(session, "get_alertmanager_alerts", {"filter_text": alert})

            if namespace:
                evidence["pods"] = await _call(session, "get_kubernetes_pods", {"namespace": namespace, "limit": 10})
                evidence["events"] = await _call(session, "get_kubernetes_events", {"namespace": namespace, "limit": 20})
                evidence["logs"] = await _call(
                    session,
                    "get_loki_logs",
                    {
                        "selector": f'{{namespace="{namespace}"}}',
                        "namespace": namespace,
                        "lookback_minutes": lookback_minutes,
                        "lines": 20,
                    },
                )

            if pod and namespace:
                evidence["pod_detail"] = await _call(
                    session,
                    "describe_kubernetes_pod",
                    {"namespace": namespace, "pod_name": pod},
                )

            if service:
                evidence["prometheus"] = await _call(
                    session,
                    "query_prometheus",
                    {
                        "query": f'up{{job=~".*{service}.*"}}',
                        "lookback_minutes": lookback_minutes,
                        "step": "60s",
                    },
                )
                if namespace:
                    evidence["service_logs"] = await _call(
                        session,
                        "get_loki_logs",
                        {
                            "selector": f'{{namespace="{namespace}"}}',
                            "namespace": namespace,
                            "search": service,
                            "lookback_minutes": lookback_minutes,
                            "lines": 20,
                        },
                    )

            print()
            print("# Evidence")
            print(_pretty(evidence))


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a read-only PLR MCP investigation.")
    parser.add_argument("--url", default=_default_url(), help="MCP streamable HTTP endpoint")
    parser.add_argument("--namespace", help="Kubernetes namespace to inspect")
    parser.add_argument("--pod", help="Pod name to describe")
    parser.add_argument("--service", help="Service or workload name to search for")
    parser.add_argument("--alert", help="Alert name or filter text to inspect in Alertmanager")
    parser.add_argument("--lookback-minutes", type=int, default=30)
    args = parser.parse_args()

    if not any([args.namespace, args.pod, args.service, args.alert]):
        parser.error("provide at least one of --namespace, --pod, --service, or --alert")

    asyncio.run(
        investigate(
            args.url,
            namespace=args.namespace,
            pod=args.pod,
            service=args.service,
            alert=args.alert,
            lookback_minutes=args.lookback_minutes,
        )
    )


if __name__ == "__main__":
    main()
