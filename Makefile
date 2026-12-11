.PHONY: bootstrap run run-tls doctor test test-fast

PY ?= .venv/bin/python

bootstrap:
	python3 -m venv .venv
	.venv/bin/pip install -r requirements.txt

run:
	$(PY) -m desktop.stitch_ui.app --role patient

run-tls:
	$(PY) -m desktop.stitch_ui.app --role patient --tls

doctor:
	$(PY) -m desktop.stitch_ui.app --role doctor

test:
	$(PY) scripts/run_tests.py   # one file per process: Qt state cannot stall the run

test-fast:
	QT_QPA_PLATFORM=offscreen $(PY) -m pytest -q tests/test_secure_login.py tests/test_stitch_ai_engines.py \
		tests/test_architecture_boundaries.py tests/test_stitch_ui_app.py
