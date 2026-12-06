SHELL := /bin/sh
.DEFAULT_GOAL := help
PREFIX ?= $(HOME)/.local
FISH_CONFIG ?= $(if $(XDG_CONFIG_HOME),$(XDG_CONFIG_HOME),$(HOME)/.config)/fish
FISH_COMPLETIONS ?= $(FISH_CONFIG)/completions

.PHONY: help doctor setup check test verify build install uninstall clean
help: ## Show available targets
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z_-]+:.*## / {printf "  %-12s %s\n", $$1, $$2}' $(MAKEFILE_LIST)
doctor: ## Check local tools without installation
	@command -v uv
	@command -v sing-box
	@command -v curl
setup: ## Install development dependencies from the lockfile
	uv sync --locked
check: ## Check Python formatting and lint
	uv run --locked ruff check .
	uv run --locked ruff format --check .
test: ## Run tests against an isolated filesystem and fake service
	uv run --locked python -m unittest discover -s tests -v
verify: check test ## Run static checks and tests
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
