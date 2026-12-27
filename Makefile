PY ?= python3
venv:
	$(PY) -m venv .venv && .venv/bin/pip install -q --no-index --find-links vendor -r requirements.txt
test:
	.venv/bin/python tests/test_core.py
verify-vendor:
	cd vendor && sha256sum -c MANIFEST.sha256 --quiet && echo VENDOR_OK
