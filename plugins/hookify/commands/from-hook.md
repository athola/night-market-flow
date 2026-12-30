---
name: from-hook
description: Convert Python SDK hooks to declarative rules
---

# /hookify:from-hook

Convert Python SDK hooks to declarative hookify rules.

## Usage

```bash
/hookify:from-hook <hook_file.py>           # Convert single hook
/hookify:from-hook --scan <hooks_dir>       # Scan directory
/hookify:from-hook <hook.py> -o rules.md    # Output to file
```

## Run

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/hook_to_hookify.py" $ARGUMENTS
```

The script prints each hook it did not convert, with the reason, to
stderr as a `Not converted:` line. It exits 1 when no hook converted.
Report the generated rules and every `Not converted:` line.

## What It Does

1. Parses Python hook AST
2. Extracts regex patterns, string checks, startswith/endswith
3. Generates equivalent hookify rule YAML
4. Writes one rule for each independent check, and one rule for checks
   joined by `and`, because a rule matches when all its conditions do
5. Reports the hooks it cannot convert, with the reason

## Example

Input hook. The converter reads the hook type from the filename
(`pre_tool_*.py`) or from a `PreToolUse`-style comment, as here:

```python
# PreToolUse
import re
def hook(context):
    if re.search(r"rm -rf /", context["command"]):
        return {"action": "block", "message": "Dangerous!"}
```

Output rule:
```yaml
---
name: block-rm-rf
event: bash
pattern: 'rm -rf /'
action: warn
---
```

Every generated rule is `action: warn`. Review it, then change it to
`block` by hand where the original hook blocked.

## Limitations

Cannot convert hooks with:
- An import of a network library or `subprocess`
- File I/O. Reading the payload from stdin is fine
- A negated check, a check nested inside another, or an `or` inside an
  `and`

## See Also

- `hookify:rule-catalog` - Browse available rules
- `hookify:install` - Install rules
