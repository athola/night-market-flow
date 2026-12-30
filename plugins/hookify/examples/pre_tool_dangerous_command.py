"""A PreToolUse hook that ``/hookify:from-hook`` can turn into rules.

``make demo-from-hook`` converts it. The two checks are independent, so
the result is two rules.
"""

import json
import re
import sys


def main() -> int:
    """Exit 2, which blocks the tool call, on a command that loses work."""
    payload = json.load(sys.stdin)
    command = payload.get("tool_input", {}).get("command", "")
    if re.search(r"git\s+reset\s+--hard", command):
        return 2
    if "mkfs" in command:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
