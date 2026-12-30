#!/usr/bin/env python3
"""Run the parseltongue CLI from an installed plugin.

The package needs only the standard library, so any ``python3`` runs it
and nothing is built in the plugin folder.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from parseltongue.cli import main

if __name__ == "__main__":
    sys.exit(main())
