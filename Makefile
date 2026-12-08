PY ?= python

.PHONY: setup test lint run benchmark
setup:
	$(PY) -m pip install -r requirements.txt ruff==0.8.0
lint:
	ruff check backend tests
test:
	$(PY) -m unittest discover tests -v
run:
	$(PY) run_demo.py
benchmark:
	$(PY) -c "import json; from backend.evaluation.benchmark import BenchmarkRunner as B; print(json.dumps(B.run_all_baselines()['comparative_metrics_table'], indent=2))"
