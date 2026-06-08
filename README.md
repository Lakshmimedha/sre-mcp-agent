<<<<<<< HEAD
# PLR Read-Only MCP

Read-only MCP server deployed in `ksp-plr-mon1-sto1` for SRE investigation work in the PLR MON cluster.

## What it does

This pod does not mutate the cluster. It only gathers evidence from:

- Prometheus
- Loki
- Kubernetes API
- Alertmanager
- Tempo

The intent is to help answer questions like:

- why did this pod go `CrashLoopBackOff`
- what alert is currently firing
- what changed around the failure window
- whether the logs, events, and metrics agree

## What was deployed

The live deployment uses:

- `serviceaccount/plr-readonly-mcp`
- `clusterrole/plr-readonly-mcp`
- `clusterrolebinding/plr-readonly-mcp`
- `configmap/plr-readonly-mcp-code`
- `deployment/plr-readonly-mcp`
- `service/plr-readonly-mcp`

The exact applied manifest is [rendered.yaml](./rendered.yaml).
The editable source template is [manifest.yaml](./manifest.yaml).

## Live service

From inside the cluster:

```bash
http://plr-readonly-mcp.monitoring.svc:8000/mcp
```

For local testing:

```bash
kubectl -n monitoring port-forward svc/plr-readonly-mcp 8000:8000
```

## Runtime Setup

New users can use the pod from a laptop with no cluster-side changes:

1. Switch your kube context to PLR MON.
```bash
kubectx ksp-plr-mon1-sto1-admin@ksp-plr-mon1-sto1
```

2. Port-forward the service.
```bash
kubectl -n monitoring port-forward svc/plr-readonly-mcp 8000:8000
```

3. Open a second terminal and create a local Python environment.
```bash
cd /Users/medsan/Downloads/SRE_WORK/AI-OST
python3 -m venv .venv
source .venv/bin/activate
pip install mcp httpx
```

4. Run a read-only investigation.
```bash
python live-plr-mcp/investigate.py --namespace monitoring --service prometheus
```

5. Check a pod failure.
```bash
python live-plr-mcp/investigate.py --namespace payments --pod thanos-query-*
```

6. Check an alert.
```bash
python live-plr-mcp/investigate.py --alert "High error rate" --lookback-minutes 60
```

## Local client

The client script is [investigate.py](./investigate.py).

Install dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install mcp httpx
```

Run a namespace investigation:

```bash
python investigate.py --namespace monitoring --service prometheus
```

Run a pod investigation:

```bash
python investigate.py --namespace payments --pod payments-service-abc123
```

Run an alert investigation:

```bash
python investigate.py --alert "High error rate" --lookback-minutes 60
```

## What You Can Investigate

This pod is useful for read-only triage and evidence gathering.

- CrashLoopBackOff pods
- OOMKilled pods
- pods with repeated restarts
- failing Deployments or ReplicaSets
- active Alertmanager alerts
- service error spikes
- missing metrics or scrape gaps
- Loki error bursts around a failure window
- Kubernetes events tied to a namespace or pod
- Tempo traces for a service or request path

Typical investigation flow:

1. Start with an alert, pod name, or service name.
2. Pull pod status and recent events.
3. Check logs for errors, crashes, or OOM messages.
4. Check Prometheus for symptom patterns.
5. Use Tempo or Alertmanager if you need supporting evidence.
6. Turn the results into an RCA note manually or in a future relay.

## Tooling exposed by the pod

- `query_prometheus`
- `get_loki_logs`
- `get_kubernetes_pods`
- `get_kubernetes_events`
- `describe_kubernetes_pod`
- `get_alertmanager_alerts`
- `get_tempo_traces`

## Notes

- The server is intentionally read-only.
- It returns evidence and investigation notes only.
- Notification relay and Teams posting are left outside the MCP server for later.

## Next Steps

If you want to build this further, the next useful additions are:

1. Add a small RCA relay service that consumes MCP results and posts them to Teams or email.
2. Add a prompt/template layer that turns raw evidence into a consistent incident summary.
3. Add namespace or team-specific investigation presets.
4. Add a pod watcher or alert watcher that triggers the MCP automatically on CrashLoopBackOff or high-error alerts.
5. Add a stored RCA history so repeated incidents can be compared with prior ones.
=======
# sre-mcp-agent
A lightweight AI-powered SRE agent that automates alert investigation using Prometheus, Loki, and Tempo — inspired by autonomous incident response patterns"
>>>>>>> 6c2091a94b4863a22aef235755d37d58fa01d19f
