.PHONY: install run test lint clean

install:
	pip install -e ".[dev]"

run:
	python bot.py

test:
	pytest -v --cov=ezexplain

lint:
	ruff check ezexplain bot.py config.py
	ruff format --check ezexplain bot.py config.py

clean:
	rm -rf __pycache__
	rm -rf data/
	rm -rf *.egg-info
	rm -rf .pytest_cache
	rm -rf .ruff_cache
	rm -rf htmlcov
	rm -rf dist
	rm -rf build
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
