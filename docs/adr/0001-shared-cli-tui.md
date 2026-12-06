# 0001. Keep the CLI and TUI in one Linux distribution

Status: Accepted

## Context

Operators need terminal interaction and scriptable commands for the same profiles
and routes. Linux and WSL are the runtime targets and the command uses the host
sing-box installation and systemd. The Python package and XDG paths already use
the `sign-box` name.

## Decision

Ship the `signboxtools` command from the `sign_box` Python package. A bare
invocation in a supported terminal starts the Textual UI. Explicit subcommands
remain usable from scripts. The CLI and TUI reuse catalog, routing, and probe
operations. Build the executable with PyInstaller on the target Linux
architecture, and keep the existing XDG namespace.

We considered maintaining a separate interactive frontend and relying on users
to install Python and all dependencies. The shared executable keeps entry-point
behavior and distribution together.

## Consequences

CLI and TUI changes often share tests. PyInstaller artifacts are built for the
target OS and architecture. Host dependencies such as sing-box, curl, and
systemd remain part of the runtime environment. User configuration stays outside
the executable and the public checkout.

See [the Makefile](../../Makefile), [the CLI](../../src/sign_box/cli.py), and
[the TUI](../../src/sign_box/tui.py).
