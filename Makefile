SHELL := /bin/sh
.DEFAULT_GOAL := help
PREFIX ?= $(HOME)/.local
FISH_CONFIG ?= $(if $(XDG_CONFIG_HOME),$(XDG_CONFIG_HOME),$(HOME)/.config)/fish
FISH_COMPLETIONS ?= $(FISH_CONFIG)/completions
REQUIRE_INTEGRATION ?= 0
SKILLSX ?= npx --yes @gertyhiler/skillsx@0.2.2
PYTHON_DIRS := src tests scripts/checks .agents/scripts

.PHONY: help doctor setup worktree-setup dev stop fmt check check-harness test verify build install uninstall clean
help: ## Show available targets
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z_-]+:.*## / {printf "  %-12s %s\n", $$1, $$2}' $(MAKEFILE_LIST)
doctor: ## Diagnose dependencies, checkout setup and Git hooks
	@sh scripts/checks/doctor.sh
setup: ## Sync locked dependencies and activate Git hooks
	uv sync --locked
	sh scripts/checks/setup-hooks.sh
worktree-setup: ## Create this worktree's own locked Python environment
	uv sync --locked
dev: ## Run the development TUI or print help outside an interactive terminal
	uv run --locked signboxtools
stop: ## Report that this checkout has no managed background processes
	@echo 'The development TUI runs in the foreground. Close it with q or Esc.' >&2
	@exit 1
fmt: ## Format tracked Python source areas
	uv run --locked ruff format $(PYTHON_DIRS)
check: ## Validate formatting, lint, hook syntax and documentation links
	uv run --locked ruff check $(PYTHON_DIRS)
	uv run --locked ruff format --check $(PYTHON_DIRS)
	python3 scripts/checks/docs_links.py
	@for hook in .githooks/* scripts/checks/*.sh; do sh -n "$$hook" || exit; done
	@if command -v fish >/dev/null; then fish -n completions/signboxtools.fish; fi
test: ## Run application and Git hook tests (REQUIRE_INTEGRATION=1 forbids skips)
	uv run --locked python scripts/checks/test_project.py $(if $(filter 1,$(REQUIRE_INTEGRATION)),--require-integration)
	uv run --locked python scripts/checks/test_hooks.py
check-harness: ## Verify the SkillsX inventory and workflow docs (Node.js required)
	$(SKILLSX) verify
	python3 .agents/skills/processes/setup-workflows/scripts/audit.py --root .
verify: ## Run check and test in order
	$(MAKE) check
	$(MAKE) test
build: ## Build the single-file executable for the current platform
	uv run --locked pyinstaller --noconfirm --onefile --name signboxtools --paths src --copy-metadata sign-box --collect-data textual \
		--add-data 'src/sign_box/base.example.json:sign_box' --add-data 'src/sign_box/service.py:sign_box' \
		src/sign_box/__main__.py
install: build ## Install the executable and Fish completion for this user
	install -d "$(DESTDIR)$(PREFIX)/bin" "$(DESTDIR)$(FISH_COMPLETIONS)"
	install -m 0755 dist/signboxtools "$(DESTDIR)$(PREFIX)/bin/signboxtools"
	install -m 0644 completions/signboxtools.fish "$(DESTDIR)$(FISH_COMPLETIONS)/signboxtools.fish"
uninstall: ## Remove the installed command and completion
	rm -f -- "$(DESTDIR)$(PREFIX)/bin/signboxtools" "$(DESTDIR)$(FISH_COMPLETIONS)/signboxtools.fish"
clean: ## Remove build output
	rm -rf -- build dist signboxtools.spec
