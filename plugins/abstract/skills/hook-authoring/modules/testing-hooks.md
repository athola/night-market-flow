# Testing Hooks

Testing strategies for hook development. Covers unit testing hook logic, mocking external dependencies, and CI/CD integration.

## Testing Philosophy

### Core Testing Principles

1. **Test Hook Logic, Not Tools**: Test your hook's behavior, not Claude's tools
2. **Mock External Dependencies**: Isolate hook logic from I/O and network
3. **Test All Paths**: Happy path, error cases, edge cases
4. **Verify Performance**: Test timing budgets and resource usage
5. **Security Testing**: Test security controls and sanitization

## Test Categories

| Category | Purpose | Budget |
|----------|---------|--------|
| Unit | Hook method logic | < 100ms |
| Integration | Hook chains, mock agent | < 500ms |
| Security | Secret sanitization, injection prevention | < 200ms |
| Performance | Timing budgets, memory bounds | Varies |

## Quick Reference

### Unit Test Pattern

```python
@pytest.mark.asyncio
async def test_hook_behavior():
    hooks = MyHooks()
    result = await hooks.on_pre_tool_use("Bash", {"command": "ls"})
    assert result is None  # or expected modification
```

### Return Value Testing

| Hook | Return None | Return Modified |
|------|-------------|-----------------|
| PreToolUse | Allow unchanged | Modified input dict |
| PostToolUse | Allow unchanged | Modified output string |
| Stop | Block with error | N/A |

### Error Handling Pattern

```python
@pytest.mark.asyncio
async def test_graceful_failure():
    hooks = ResilientHooks()
    # Even with invalid input, should return None (allow)
    result = await hooks.on_pre_tool_use("Bash", {"invalid": "input"})
    assert result is None
```

### A Crash Looks Like Consent

A command hook that raises exits 1, and Claude Code continues without it.
One that wraps `main` in `except Exception` exits 0. A guard that crashed
on some input and a guard that approved it look the same, so test that
hostile text gets a decision, and do not stop at the exit code.

Text worth a test: half an emoji (`"\ud83d"`, which Python cannot write
as UTF-8), a null byte in a path, a 300-character file name, and a
transcript cut in the middle of a line. In this repository
`make fuzz-hooks ONLY=<path>` searches for more, and reports exceptions a
broad handler swallowed.

A guard on shell commands also needs every spelling of the command:
quoted, in `$(...)`, after `if`, in `eval`. Parse it with a vendored copy
of `leyline.shell_command` instead of matching the raw string.

## Security Test Checklist

- [ ] API keys redacted from logs
- [ ] Passwords sanitized in output
- [ ] Path traversal blocked
- [ ] Command injection prevented
- [ ] Allowed operations permitted

## Performance Targets

| Operation | P50 | P95 | Max |
|-----------|-----|-----|-----|
| PreToolUse validation | < 50ms | < 100ms | < 200ms |
| PostToolUse logging | < 100ms | < 500ms | < 1s |
| Memory per 10K ops | < 10MB | < 20MB | < 50MB |

## Test Fixtures

### Essential Fixtures

```python
@pytest.fixture
def temp_log_file():
    with tempfile.NamedTemporaryFile(suffix=".log") as f:
        yield Path(f.name)


@pytest.fixture
def mock_file_system():
    mock_fs = MagicMock()
    mock_fs.exists.return_value = True
    return mock_fs
```

## Testing Checklist

Before deploying hooks, verify:

- [ ] **Unit Tests**: All hook methods tested
- [ ] **Happy Path**: Normal operations work
- [ ] **Error Cases**: Errors handled gracefully
- [ ] **Edge Cases**: Boundary conditions tested
- [ ] **Security**: Secret sanitization verified
- [ ] **Performance**: Timing budgets met
- [ ] **Memory**: No memory leaks
- [ ] **Integration**: Works with mock agent
- [ ] **Coverage**: > 90% line coverage

## Detailed Examples

For more test examples including:
- Full unit test suites
- Integration test patterns
- Security test cases
- Performance benchmarks
- CI/CD configuration

See `Skill(abstract:hook-authoring)` for full hook development patterns including test examples.

## Related Modules

See the Module References section in `SKILL.md` for the full module list and
what each one covers. The hub owns that index so the modules do not have to
keep parallel copies of it in sync.
