PY ?= python3
venv:
	$(PY) -m venv .venv && .venv/bin/pip install -q -r requirements.txt
test:
	.venv/bin/python tests/test_core.py
