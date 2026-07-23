PYTHON ?= python3
NODE ?= node

.PHONY: test test-python test-node lint hygiene verify

test: test-python test-node

test-python:
	$(PYTHON) -m unittest discover tests -v

test-node:
	$(NODE) --test tests/*.test.mjs

lint:
	$(PYTHON) -m compileall -q scripts tests
	/bin/sh -n install.sh
	/bin/sh -n uninstall.sh
	/bin/sh -n scripts/skill-help.sh

hygiene:
	$(PYTHON) scripts/check_release_hygiene.py

verify: test lint hygiene
