PYTHON ?= python3
PLUGIN_DIR ?= $(HOME)/Library/Application Support/xbar/plugins
PLUGIN_FILE ?= colima-plugin.30s.py

.PHONY: help install test lint i t l
help:
	@echo "make test | make install [PLUGIN_DIR=...] [PLUGIN_FILE=colima-plugin.30s.py]"
i: install
install:
	@mkdir -p "$(PLUGIN_DIR)"
	@install -m 755 colima-plugin.30s.py "$(PLUGIN_DIR)/$(PLUGIN_FILE)"
l: lint
lint:
	$(PYTHON) -c "compile(open('colima-plugin.30s.py').read(), 'colima-plugin.30s.py', 'exec')"
t: test
test: lint
	$(PYTHON) -B -m unittest discover -s tests -v
