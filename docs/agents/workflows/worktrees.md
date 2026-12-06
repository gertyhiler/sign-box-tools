# Worktrees

Use the active environment's worktree location and attach the checkout when
required. Run `make worktree-setup` in the new checkout. It prepares a separate
locked Python environment and can be repeated. Run `make setup` to activate
the repository's Git hooks if needed. `make doctor` reports missing tools and
environment setup.

Application configuration lives in the user's XDG directories. Use temporary
XDG paths for tests requiring isolated application state. Check the worktree
status before cleanup and follow the current request for deletion or branch
changes. See [Testing](../../TESTING.md) for verification commands.
