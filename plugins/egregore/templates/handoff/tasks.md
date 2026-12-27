---
schema: nightshift/tasks@1
item: NS-000
tasks:
  - id: T1
    kind: red
    title: A failing check that proves the defect exists
    files: [path/to/test_file.py]
    change: What to add, specifically enough to act on without asking.
    evidence:
      command: uv run pytest path/to/test_file.py::test_name -q
      expect: fail
      # Required with expect: fail. A nonzero exit alone also covers a
      # check that never ran (pytest exits 4 on a typo, 5 on no tests).
      match: "1 failed"
    depends_on: []
  - id: T2
    kind: green
    title: The smallest change that turns T1 green
    files: [path/to/source.py]
    change: What to change.
    # Only when this task means to delete or skip a test. Without it, a
    # change that does so fails however green the evidence is.
    # removes_tests: "total() is gone, see issue 12"
    evidence:
      command: uv run pytest path/to/test_file.py::test_name -q
      expect: pass
      # Text only a real run prints. Some runners exit 0 when the name
      # selects no test, and not every one says so.
      match: "1 passed"
    depends_on: [T1]
---
