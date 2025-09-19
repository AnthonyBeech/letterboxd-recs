.DEFAULT_GOAL := help
SHELL := /bin/bash

UV := UV_CACHE_DIR=.uv_cache uv

.PHONY: help install update lint format run clean

help:
	@echo "Available targets:"
	@echo "  install   - Create or update the managed virtual environment"
	@echo "  update    - Upgrade dependencies to latest allowed versions"
	@echo "  lint      - Run Ruff checks"
	@echo "  format    - Apply Ruff formatting"
	@echo "  run       - Start the API locally"
	@echo "  clean     - Remove virtual environment and caches"

install:
	$(UV) sync

update:
	$(UV) lock --upgrade
	$(UV) sync

lint:
	$(UV) run ruff check src

format:
	$(UV) run ruff format src

run:
	$(UV) run uvicorn letterboxd_recs.api:app --reload

clean:
	rm -rf .venv .uv_cache
