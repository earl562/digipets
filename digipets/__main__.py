"""Package entrypoint for Digipets."""

from __future__ import annotations

import sys

from digipets.ui.cli import main


if __name__ == "__main__":
    raise SystemExit(main())
