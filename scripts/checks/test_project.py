"""Run project tests and fail if a selected module discovers no tests."""

import sys
import unittest
from pathlib import Path

STANDARD_TESTS = ("test_ipcheck.py", "test_routing.py", "test_sign_box.py", "test_tui.py")


def main(names):
    suite = unittest.TestSuite()
    for name in names or STANDARD_TESTS:
        if not (Path("tests") / name).is_file():
            raise ValueError(f"Required test module is missing: {name}")
        module = unittest.TestLoader().discover("tests", pattern=name)
        if not module.countTestCases():
            raise ValueError(f"No tests discovered in {name}")
        suite.addTests(module)
    return int(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except ValueError as error:
        sys.exit(str(error))
