# Search Patterns Module

How to find knowledge already captured in a review chamber.

## From the CLI

The CLI reads a chamber and has no search of its own. Export the rooms
you need and search the markdown:

```bash
# Ids for --palace
uv tool run --with-editable "${CLAUDE_PLUGIN_ROOT}" python \
  "${CLAUDE_PLUGIN_ROOT}/scripts/memory_palace_cli.py" review-room palaces

# Search one room
uv tool run --with-editable "${CLAUDE_PLUGIN_ROOT}" python \
  "${CLAUDE_PLUGIN_ROOT}/scripts/memory_palace_cli.py" review-room export \
  --palace <project_id> --room decisions | rg -i "authentication"

# Export every room for documentation
uv tool run --with-editable "${CLAUDE_PLUGIN_ROOT}" python \
  "${CLAUDE_PLUGIN_ROOT}/scripts/memory_palace_cli.py" review-room export \
  --palace <project_id> > docs/review-decisions.md
```

Rooms are `decisions`, `patterns`, `standards` and `lessons`.

## From Python

`ProjectPalaceManager.search_review_chamber` matches text, and filters
by room and tag:

```python
from memory_palace import ProjectPalaceManager

results = ProjectPalaceManager().search_review_chamber(
    project_id,
    "authentication",
    room_type="decisions",   # optional
    tags=["security"],       # optional, any of these
    semantic=False,          # True ranks by hashed-embedding similarity
    sort_by="recency",       # or "importance", for text matches
)
```

Semantic results are ordered by score and capped at 50.

## When to Look

Search before the work where earlier reviews are likely to bear on it:

- opening a pull request in an area with review history
- reviewing a change to that area
- investigating a bug that may have been discussed before

Quote the entry's source PR when you use it, so the reader can check
whether the decision still holds.
