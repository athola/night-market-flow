---
description: Show challenge accuracy stats, weak areas, streak, and retests due
---

# Gauntlet Progress

Show developer challenge statistics.

## Steps

1. Run the tracker, which reads the developer's history from
   `.gauntlet/progress/`:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/progress_tracker.py" .gauntlet \
     --developer "$(git config user.email)"
   ```

2. Show its output, then name the most useful next step: entries due
   for a retest first, then the sure-but-wrong list, then untested
   categories.

Report `untested` as untested. It is missing evidence, and calling it
weak or strong would be a guess. The share of entries tested is not a
goal: it says where nobody has looked.
