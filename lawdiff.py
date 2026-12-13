"""Compatibility entry point for uv run lawdiff.py."""

from lawdiff.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
