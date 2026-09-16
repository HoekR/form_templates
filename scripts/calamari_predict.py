#!/usr/bin/env python3
"""Run Calamari prediction with its legacy protobuf compatibility mode."""
from __future__ import annotations

import os
import subprocess
import sys


def main() -> int:
    env = os.environ.copy()
    env.setdefault("PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION", "python")
    return subprocess.call(["calamari-predict", *sys.argv[1:]], env=env)


if __name__ == "__main__":
    raise SystemExit(main())