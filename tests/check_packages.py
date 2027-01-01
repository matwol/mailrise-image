"""Run inside the final image with requirements.lock on standard input."""

import re
import sys
from importlib.metadata import distributions


def installed():
    for package in distributions():
        name = re.sub(r"[-_.]+", "-", package.name).lower()
        yield f"{name}=={package.version}"


expected = ["mailrise==1.4.0.dev1"]
expected.extend(line.split()[0] for line in sys.stdin if line.strip() and not line.startswith("#"))
actual = sorted(installed())
if actual != sorted(expected):
    sys.exit(f"Expected {sorted(expected)}, installed {actual}")
