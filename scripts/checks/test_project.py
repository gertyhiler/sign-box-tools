"""Run project tests and fail if a selected module discovers no tests."""

import argparse
import shutil
import sys
import unittest
from pathlib import Path

STANDARD_TESTS = ("test_ipcheck.py", "test_routing.py", "test_sign_box.py", "test_tui.py")
INTEGRATION_TESTS = {
    "test_routing.py": "test_routing.RoutingTests.test_check_apply_and_keep_routing_on_vpn_switch",
    "test_sign_box.py": "test_sign_box.CatalogTests.test_real_socks_probe_with_local_http",
}


def test_ids(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from test_ids(item)
        else:
            yield item.id()


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--require-integration", action="store_true", help="require integration tests and forbid skips"
    )
    parser.add_argument("names", nargs="*")
    args = parser.parse_args(argv)
    names = args.names or STANDARD_TESTS
    if args.require_integration:
        missing = [command for command in ("sing-box", "curl") if not shutil.which(command)]
        if missing:
            raise ValueError(f"Install integration tools: {', '.join(missing)}.")
    suite = unittest.TestSuite()
    for name in names:
        if not (Path("tests") / name).is_file():
            raise ValueError(f"Required test module is missing: {name}")
        module = unittest.TestLoader().discover("tests", pattern=name)
        if not module.countTestCases():
            raise ValueError(f"No tests discovered in {name}")
        if (
            args.require_integration
            and name in INTEGRATION_TESTS
            and INTEGRATION_TESTS[name] not in set(test_ids(module))
        ):
            raise ValueError(f"Required integration test was not discovered: {INTEGRATION_TESTS[name]}.")
        suite.addTests(module)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if args.require_integration and result.skipped:
        raise ValueError("A required test was skipped.")
    return int(not result.wasSuccessful())


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except ValueError as error:
        sys.exit(str(error))
