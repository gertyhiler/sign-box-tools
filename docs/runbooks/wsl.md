# Linux and WSL runbook

## Build and stage

From a source checkout on the target Linux architecture:

```bash
make setup
make doctor
make verify
make build
dist/signboxtools --version
dist/signboxtools --help
```

For an installer smoke test, use a disposable destination:

```bash
stage=$(mktemp -d)
make install DESTDIR="$stage"
"$stage$HOME/.local/bin/signboxtools" --version
```

`make install` without `DESTDIR` updates the executable and the Fish completion
in the user's paths. Use the target machine's XDG directories for runtime
configuration.

## Check the working tunnel

```bash
signboxtools status
signboxtools routing list
signboxtools routing check
signboxtools ip check
signboxtools test PROFILE_ID
```

Status, routing check and IP diagnostics are read-only with respect to the
running service. Compare before and after when verifying an installation that
should retain the live configuration and process. Diagnose from the operating
system where the app runs, since Windows and WSL may use different network paths.

Candidate tests under TUN use the authenticated direct relay when configured.
The operator can explicitly run `signboxtools probe-relay` once to install it
and restart the service. The sing-box systemd unit must be active and its
`ExecStart` must load `/etc/sing-box` via `-C` or `--config-directory`.
Applying a VPN or new routing selection uses sudo,
then checks system HTTPS and restores the previous configuration if that check
fails. System configuration backups are under `/var/backups/sign-box`.
