.PHONY: install install-dev test lint format run clean

install:
	pip install -e .
	playwright install chromium

install-dev:
	pip install -e ".[dev]"
	playwright install chromium

test:
	pytest -v

lint:
	ruff check src tests

format:
	black src tests examples

run:
	akhara-ocr $(ARGS)

clean:
	rm -rf build dist *.egg-info src/*.egg-info
	find . -type d -name "__pycache__" -exec rm -rf {} +
