PYTHON ?= python3
VENV ?= .venv
PORT ?= 8000

.PHONY: help venv install port-forward investigate-health investigate-alert investigate-pod investigate-service

help:
	@echo "make venv               - create a local virtual environment"
	@echo "make install            - install python client dependencies"
	@echo "make port-forward       - forward the live MCP service to localhost:8000"
	@echo "make investigate-health - run a basic read-only investigation against monitoring/prometheus"
	@echo "make investigate-alert  - run an alert investigation (set ALERT='...')"
	@echo "make investigate-pod    - run a pod investigation (set NS='...' POD='...')"
	@echo "make investigate-service - run a service investigation (set NS='...' SERVICE='...')"

venv:
	$(PYTHON) -m venv $(VENV)

install: venv
	. $(VENV)/bin/activate && pip install mcp httpx

port-forward:
	kubectl -n monitoring port-forward svc/plr-readonly-mcp $(PORT):8000

investigate-health:
	. $(VENV)/bin/activate && python investigate.py --namespace monitoring --service prometheus

investigate-alert:
	. $(VENV)/bin/activate && python investigate.py --alert "$${ALERT:-High error rate}" --lookback-minutes "$${LOOKBACK:-60}"

investigate-pod:
	. $(VENV)/bin/activate && python investigate.py --namespace "$${NS:?set NS}" --pod "$${POD:?set POD}"

investigate-service:
	. $(VENV)/bin/activate && python investigate.py --namespace "$${NS:?set NS}" --service "$${SERVICE:?set SERVICE}"
