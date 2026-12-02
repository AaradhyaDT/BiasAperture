.PHONY: help install install-direct test test-serial test-parallel lint format verify ci ci-disable ci-enable audit pdf reconcile check-reports ui ui-static sync clean

# Cross-platform environment resolution
ifeq ($(OS),Windows_NT)
	PYTHON ?= python
	SYNC_RUNNER = cmd /c scripts\sync.bat
else
	PYTHON ?= python3
	ifneq ($(shell which pwsh 2>/dev/null),)
		SYNC_RUNNER = pwsh -File ./scripts/sync.ps1
	else
		SYNC_RUNNER = ./scripts/sync.sh
	endif
endif

help:
	@echo "BiasAperture — Engineering & Build Automation"
	@echo ""
	@echo "Usage:"
	@echo "  make test          Run full test suite (serial default)"
	@echo "  make test-serial   Run full test suite serially in a single process (--serial)"
	@echo "  make test-parallel Run full test suite concurrently via pytest-xdist (--parallel)"
	@echo "  make lint          Run ruff linter check"
	@echo "  make format        Run ruff code formatter"
	@echo "  make verify        Run deterministic verification suite (AST, lint, SHA, report integrity)"
	@echo "  make ci            Run full local CI pipeline (format check, lint, verify, pytest)"
	@echo "  make ci-disable    Disable GitHub Actions workflows on origin"
	@echo "  make ci-enable     Re-enable GitHub Actions workflows on origin"
	@echo "  make audit         Run CLI audit pipeline on sample predictions"
	@echo "  make pdf           Export HTML compliance report to A4 PDF"
	@echo "  make reconcile     Self-heal and regenerate all HTML reports and companion PDFs"
	@echo "  make check-reports Audit reports against offline contract and consistency"
	@echo "  make ui            Launch interactive Audit Studio GUI"
	@echo "  make ui-static     Build standalone zero-Python BiasAperture_Audit_Studio.html"
	@echo "  make sync          Synchronize across remotes (compulsory: origin, duo; optional: org)"
	@echo "  make install       Install project and core/fairness dependencies via uv"
	@echo "  make install-direct Install core, fairness, PyTorch, and Visual XAI dependencies via uv"
	@echo "  make clean         Remove bytecode, pytest, and ruff cache artifacts"

install:
	uv sync --extra fairness

install-direct:
	uv sync --extra fairness --extra direct

test:
	uv run --extra dev pytest

test-serial:
	uv run --extra dev pytest --serial

test-parallel:
	uv run --extra dev pytest -n auto --dist loadfile

lint:
	uv run --extra dev ruff check src/

format:
	uv run --extra dev ruff format src/

verify:
	uv run --extra dev python scripts/verify.py

ci:
	@echo "[####............] 25% [1/4] Ruff format check"
	uv run --extra dev ruff format --check --diff src/
	@echo "[########........] 50% [2/4] Ruff lint check"
	uv run --extra dev ruff check src/
	@echo "[############....] 75% [3/4] Deterministic verification (scripts/verify.py)"
	uv run --extra dev python scripts/verify.py
	@echo "[################] 100% [4/4] Full pytest suite (-v)"
	uv run --extra dev pytest -v --tb=short

ci-disable:
	gh workflow disable ci.yml pr-title.yml audit-trail-linker.yml sync-drive.yml

ci-enable:
	gh workflow enable ci.yml pr-title.yml audit-trail-linker.yml sync-drive.yml

audit:
	uv run --extra dev python scripts/build_reference_audit.py --predictions-file docs/research/reference_audit_records.csv --output-dir docs/research
	uv run --extra dev python scripts/render_reference_report.py

pdf:
	uv run --extra dev python scripts/export_report_pdf.py report/audit_report_val_resnet_race.html report/audit_report_val_resnet_race.pdf

reconcile:
	uv run --extra dev python scripts/reconcile_reports.py --heal

check-reports:
	uv run --extra dev python scripts/reconcile_reports.py --check

ui:
	uv run --extra dev python -m bias_aperture.cli ui

ui-static:
	uv run --extra dev python -m bias_aperture.cli ui --export-static BiasAperture_Audit_Studio.html

sync:
	$(SYNC_RUNNER) $(ARGS)

clean:
	$(PYTHON) -c "import shutil, pathlib; [shutil.rmtree(p, ignore_errors=True) for p in pathlib.Path('.').rglob('__pycache__')]; [shutil.rmtree(p, ignore_errors=True) for p in pathlib.Path('.').glob('.*_cache')]"
