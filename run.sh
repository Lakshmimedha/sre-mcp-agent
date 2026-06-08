#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 1 ]]; then
  cat <<'EOF'
usage:
  ./run.sh port-forward
  ./run.sh health
  ./run.sh alert "High error rate"
  ./run.sh pod <namespace> <pod>
  ./run.sh service <namespace> <service>
EOF
  exit 1
fi

cmd="$1"
shift || true

case "$cmd" in
  port-forward)
    kubectl -n monitoring port-forward svc/plr-readonly-mcp 8000:8000
    ;;
  health)
    python3 live-plr-mcp/investigate.py --namespace monitoring --service prometheus
    ;;
  alert)
    python3 live-plr-mcp/investigate.py --alert "${1:-High error rate}" --lookback-minutes "${LOOKBACK:-60}"
    ;;
  pod)
    if [[ $# -lt 2 ]]; then
      echo "usage: ./run.sh pod <namespace> <pod>"
      exit 1
    fi
    python3 live-plr-mcp/investigate.py --namespace "$1" --pod "$2"
    ;;
  service)
    if [[ $# -lt 2 ]]; then
      echo "usage: ./run.sh service <namespace> <service>"
      exit 1
    fi
    python3 live-plr-mcp/investigate.py --namespace "$1" --service "$2"
    ;;
  *)
    echo "unknown command: $cmd"
    exit 1
    ;;
esac
