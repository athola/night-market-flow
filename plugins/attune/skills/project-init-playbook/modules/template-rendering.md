# Template Rendering Module

Render templates with collected metadata and copy to project.

## Template Variables

Available in all templates:

```python
{
    "PROJECT_NAME": "my-awesome-project",  # Project name with hyphens
    "PROJECT_MODULE": "my_awesome_project",  # Python module name (underscores)
    "AUTHOR": "Alex Thola",  # Author name
    "EMAIL": "alex@example.com",  # Author email
    "PYTHON_VERSION": "3.12",  # Python version (e.g., "3.12")
    "PYTHON_VERSION_SHORT": "312",  # Short version (e.g., "312")
    "LICENSE": "MIT",  # License type
    "DESCRIPTION": "A CLI tool",  # Short description
    "YEAR": "2026",  # Current year
}
```

## Template Syntax

Use simple `{{VARIABLE}}` replacement:

```toml
# pyproject.toml.template
[project]
name = "{{PROJECT_NAME}}"
version = "0.1.0"
description = "{{PROJECT_DESCRIPTION}}"
authors = [
    {name = "{{AUTHOR}}", email = "{{EMAIL}}"}
]
```

## Rendering Process

### 1. Preview

`${CLAUDE_PLUGIN_ROOT}` is not substituted in a file loaded by
`Read`. Set it to the attune plugin directory before running this.

```bash
python3 "${CLAUDE_PLUGIN_ROOT:?set it to the attune plugin root}/scripts/attune_init.py" \
  --lang python --name my-project --dry-run
```

### 2. Render

Run the same command without `--dry-run`. It fills in every template for
the language and writes each file to its place in the project. Pass
`--author`, `--email`, `--description` and `--python-version` to set the
variables above.

### 3. Handle Conflicts

The preview marks an existing file as `Would overwrite`. The script asks
about each one, and a session cannot answer that prompt. Ask the user
first, then pick one:

- **Keep the existing files**: run `attune_upgrade.py --force`, which
  writes only what is missing
- **Replace them**: run `attune_init.py --force --backup`, which copies
  each old file to a backup folder first

## Safety Checks

### Before Rendering

- ✅ Check output file doesn't exist (unless --force)
- ✅ Validate all template variables are provided
- ✅ Check write permissions on output directory

### During Rendering

- ✅ Create parent directories if needed
- ✅ Log each file created
- ✅ Track success/failure for each template

### After Rendering

- ✅ Verify all expected files created
- ✅ Check file permissions are correct
- ✅ Run basic validation (e.g., `make help`)

## Error Handling

**Template variable missing**:
```python
# In template: {{UNKNOWN_VAR}}
# Result: Leaves {{UNKNOWN_VAR}} unchanged (visible in output)
# Better: Raise error before rendering
```

**Write permission denied**:
```python
try:
    output_path.write_text(rendered)
except PermissionError:
    print(f"✗ Permission denied: {output_path}")
    print("  Try: chmod +w .")
```

**Directory creation fails**:
```python
try:
    output_path.parent.mkdir(parents=True, exist_ok=True)
except OSError as e:
    print(f"✗ Cannot create directory: {e}")
```

## Post-Rendering Actions

### Python Projects

1. **Create source structure**:
   ```python
   src_dir = Path("src") / metadata["PROJECT_MODULE"]
   src_dir.mkdir(parents=True, exist_ok=True)

   (src_dir / "__init__.py").write_text(
       f'"""{{metadata["PROJECT_MODULE"]}} package."""\n\n__version__ = "0.1.0"\n'
   )
   ```

2. **Create tests directory**:
   ```python
   tests_dir = Path("tests")
   tests_dir.mkdir(exist_ok=True)
   (tests_dir / "__init__.py").write_text("")
   ```

3. **Initialize README** (if doesn't exist):
   ```python
   readme = Path("README.md")
   if not readme.exists():
       readme.write_text(f"# {metadata['PROJECT_NAME']}\n\n...")
   ```

## Validation

After all templates rendered:

```bash
# Check Makefile works
make help

# Check git status
git status

# Verify directory structure
tree -L 2
```

## Success Criteria

- ✅ All templates rendered without errors
- ✅ No unresolved template variables in output
- ✅ All directories created successfully
- ✅ File permissions correct (644 for files, 755 for directories)
- ✅ `make help` runs successfully

## Examples

### Example 1: Successful Rendering

```
Rendering templates...
  ✓ .gitignore
  ✓ pyproject.toml
  ✓ Makefile
  ✓ .pre-commit-config.yaml
  ✓ .github/workflows/test.yml
  ✓ .github/workflows/lint.yml
  ✓ .github/workflows/typecheck.yml

Creating project structure...
  ✓ src/my_awesome_project/__init__.py
  ✓ tests/__init__.py
  ✓ README.md

All templates rendered successfully!
```

### Example 2: Handling Conflicts

```
Rendering templates...
  ✓ .gitignore
  ⊘ pyproject.toml (skipped - file exists)
  ? Makefile
    File exists. Overwrite? [y/N]: n
  ⊘ Makefile (skipped - user declined)
  ✓ .pre-commit-config.yaml
  ...
```
