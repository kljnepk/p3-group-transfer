"""Check the regression suite and the reference implementation."""
import io
import json
from pathlib import Path
import platform
import sqlite3
import sys
import tempfile
import unittest

import p3_runtime as rt
from tests.legacy_r002 import run_tests


def verify():
    root = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory() as folder:
        legacy = run_tests(Path(folder) / "legacy", rt)
        if legacy["status"] != "PASS":
            print((Path(folder) / "legacy" / "UNIT_TESTS.txt").read_text(), file=sys.stderr)
    suite = unittest.defaultTestLoader.discover(str(root / "tests"), pattern="test_*.py")
    details = io.StringIO()
    result = unittest.TextTestRunner(stream=details, verbosity=2).run(suite)
    print(details.getvalue(), file=sys.stderr)
    success = result.wasSuccessful() and result.testsRun > 0 and legacy["status"] == "PASS" and legacy["tests_run"] == 40
    return {"status": "PASS" if success else "FAIL",
            "python": platform.python_version(), "sqlite": sqlite3.sqlite_version,
            "os": platform.system(), "architecture": platform.machine(),
            "new_tests": result.testsRun, "new_failures": len(result.failures),
            "new_errors": len(result.errors), "legacy_tests": legacy["tests_run"],
            "legacy_failures": legacy["failures"], "legacy_errors": legacy["errors"]}


if __name__ == "__main__":
    report = verify()
    print(json.dumps(report, indent=2, sort_keys=True))
    sys.exit(0 if report["status"] == "PASS" else 1)
