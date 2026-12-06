# Module map

| Area | Code and tests |
| --- | --- |
| Command parsing and profile operations | [cli.py](../../src/sign_box/cli.py); [test_sign_box.py](../../tests/test_sign_box.py) |
| Terminal UI and settings | [tui.py](../../src/sign_box/tui.py); [test_tui.py](../../tests/test_tui.py) |
| Subscription catalog and user paths | [subscriptions.py](../../src/sign_box/subscriptions.py), [storage.py](../../src/sign_box/storage.py); [test_sign_box.py](../../tests/test_sign_box.py) |
| Group selection and rule files | [routing.py](../../src/sign_box/routing.py); [test_routing.py](../../tests/test_routing.py) |
| Compilation, probes and IPv4 diagnostics | [runtime.py](../../src/sign_box/runtime.py), [ipcheck.py](../../src/sign_box/ipcheck.py); [test_ipcheck.py](../../tests/test_ipcheck.py) |
| Privileged install and rollback | [service.py](../../src/sign_box/service.py); [test_sign_box.py](../../tests/test_sign_box.py) |

The [architecture](../ARCHITECTURE.md) explains how the modules compose.
Use the [testing contract](../TESTING.md) to select checks for each change.
