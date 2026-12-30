#!/usr/bin/env python3
"""Run all dungeon and raid regressions without a server or an overlaid core."""
from pathlib import Path
import subprocess
import sys


def main():
    root = Path(__file__).resolve().parent
    names = ("dungeon", "healing", "interrupts", "majordomo", "naxx", "purge")
    failures = []
    for name in names:
        print(f"--- {name} ---", flush=True)
        try:
            subprocess.run([sys.executable, "-B", str(root / (name + ".py"))], check=True, timeout=120)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            print(exc, file=sys.stderr)
            failures.append(name)
    print(f"{len(names)-len(failures)}/{len(names)} decision suites passed")
    if failures:
        raise SystemExit("Failed " + ", ".join(failures))


if __name__ == "__main__":
    main()
