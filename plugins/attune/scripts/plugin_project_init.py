#!/usr/bin/env python3
"""Initialize Claude Code plugin projects with attune + abstract integration."""

import argparse
import json
import sys
from pathlib import Path

from attune_init import copy_templates, initialize_git
from template_engine import get_default_variables, validate_project_name


def _write_new(path: Path, content: str, force: bool) -> None:
    """Write *content* unless the file is already there."""
    if path.exists() and not force:
        print(f"⊘ Skipped (exists): {path}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    print(f"✓ Created: {path}")


def create_plugin_structure(
    project_path: Path, plugin_name: str, force: bool = False
) -> None:
    """Create Claude Code plugin directory structure.

    Args:
        project_path: Path to plugin root
        plugin_name: Name of the plugin
        force: Overwrite files that already exist

    """
    validate_project_name(plugin_name)
    description = f"Description of {plugin_name} plugin"

    # Create plugin directories
    dirs = [
        ".claude-plugin",
        "commands",
        "skills",
        "agents",
        "hooks",
        "scripts",
        "tests",
        "docs",
    ]

    for dir_name in dirs:
        dir_path = project_path / dir_name
        dir_path.mkdir(parents=True, exist_ok=True)
        print(f"✓ Created: {dir_path}")

    manifest = {
        "name": plugin_name,
        "version": "0.1.0",
        "description": description,
        "commands": [],
        "skills": [],
        "agents": [],
        "keywords": [],
        "author": {"name": "Your Name", "url": "https://github.com/yourusername"},
        "license": "MIT",
    }
    metadata = {
        "name": plugin_name,
        "version": "0.1.0",
        "description": description,
        "category": "development-tools",
        "tags": [],
        "compatibility": {"claude_code_min_version": "2.0.0"},
    }
    for filename, data in (("plugin.json", manifest), ("metadata.json", metadata)):
        _write_new(
            project_path / ".claude-plugin" / filename,
            json.dumps(data, indent=2) + "\n",
            force,
        )

    # Create README.md
    readme = project_path / "README.md"
    _write_new(
        readme,
        f"""# {plugin_name.title()}

Claude Code plugin for...

## Installation

```bash
claude plugins install {plugin_name}
```

## Commands

| Command | Description |
|---------|-------------|
| `/{plugin_name}:example` | Example command |

## Skills

| Skill | Description | Use When |
|-------|-------------|----------|
| `example-skill` | Example skill | When you need... |

## Development

```bash
# Validate plugin structure
/abstract:validate-plugin {plugin_name}

# Test skills
make test

# Format code
make format
```

## License

MIT
""",
        force,
    )


def _create_example_skill(project_path: Path, plugin_name: str, force: bool) -> None:
    example_skill_dir = project_path / "skills" / "example-skill"
    skill_md = example_skill_dir / "SKILL.md"
    _write_new(
        skill_md,
        f"""---
name: example-skill
description: Example skill for {plugin_name} plugin
tools: [Read, Write, Bash]
---

# Example Skill

Example skill demonstrating {plugin_name} plugin capabilities.

## Use When

- Example use case 1
- Example use case 2

## Workflow

1. **Step 1**: Do something
2. **Step 2**: Do something else
3. **Step 3**: Verify results

## Examples

### Example 1

```
User: /example-command
Assistant: [executes skill]
```

## Related Skills

- `{plugin_name}:other-skill` - Related functionality
""",
        force,
    )


def _create_example_command(project_path: Path, plugin_name: str, force: bool) -> None:
    example_command = project_path / "commands" / "example.md"
    _write_new(
        example_command,
        f"""---
name: example
description: Example command for {plugin_name} plugin
---

# Example Command

Example command demonstrating {plugin_name} plugin functionality.

## Usage

```bash
/{plugin_name}:example [args]
```

## What This Command Does

1. Step 1
2. Step 2
3. Step 3

## Examples

### Example 1

```bash
/{plugin_name}:example --option value
```

## Related Commands

- `/{plugin_name}:other` - Related command
""",
        force,
    )


def _copy_hook_templates(project_path: Path, force: bool) -> None:
    script_dir_hooks = Path(__file__).parent.parent / "templates" / "hooks"
    if not script_dir_hooks.is_dir():
        return
    hooks_dir = project_path / "hooks"
    hooks_dir.mkdir(exist_ok=True)
    for template_file in script_dir_hooks.glob("*.template"):
        dest_name = template_file.stem
        dest_path = hooks_dir / dest_name
        if not dest_path.exists() or force:
            dest_path.write_text(template_file.read_text())
            print(f"  Created: {dest_path}")
    print("  TDD hook templates installed to hooks/")


def _create_plugin_structure_test(
    project_path: Path, plugin_name: str, force: bool
) -> None:
    test_file = project_path / "tests" / "test_plugin_structure.py"
    _write_new(
        test_file,
        f'''"""Test {plugin_name} plugin structure."""

import json
from pathlib import Path
import pytest


PLUGIN_ROOT = Path(__file__).parent.parent


def test_plugin_json_exists():
    """Verify plugin.json exists and is valid."""
    plugin_json = PLUGIN_ROOT / ".claude-plugin" / "plugin.json"
    assert plugin_json.exists(), "plugin.json not found"

    with open(plugin_json) as f:
        data = json.load(f)

    assert data["name"] == "{plugin_name}"
    assert "version" in data
    assert "commands" in data
    assert "skills" in data


def test_metadata_json_exists():
    """Verify metadata.json exists."""
    metadata_json = PLUGIN_ROOT / ".claude-plugin" / "metadata.json"
    assert metadata_json.exists(), "metadata.json not found"


def test_readme_exists():
    """Verify README.md exists."""
    readme = PLUGIN_ROOT / "README.md"
    assert readme.exists(), "README.md not found"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
''',
        force,
    )


def initialize_plugin_project(
    project_path: Path,
    plugin_name: str,
    author: str = "Your Name",
    email: str = "you@example.com",
    force: bool = False,
) -> None:
    """Initialize a Claude Code plugin project.

    Args:
        project_path: Path to project directory
        plugin_name: Name of the plugin
        author: Author name
        email: Author email
        force: Force overwrite without prompting

    """
    print(f"\n{'=' * 60}")
    print("Claude Code Plugin Project Initialization")
    print(f"{'=' * 60}")
    print(f"Plugin: {plugin_name}")
    print(f"Path: {project_path}")
    print(f"{'=' * 60}\n")

    initialize_git(project_path, force=force)
    create_plugin_structure(project_path, plugin_name, force)

    variables = get_default_variables(
        project_name=plugin_name,
        language="python",
        author=author,
        email=email,
        description=f"Claude Code plugin for {plugin_name}",
    )

    script_dir = Path(__file__).parent
    templates_root = script_dir.parent / "templates"

    copy_templates(
        language="python",
        project_path=project_path,
        variables=variables,
        templates_root=templates_root,
        force=force,
    )

    for package in ("scripts", "tests"):
        _write_new(project_path / package / "__init__.py", "", force)

    _create_example_skill(project_path, plugin_name, force)
    _create_example_command(project_path, plugin_name, force)
    _copy_hook_templates(project_path, force)
    _create_plugin_structure_test(project_path, plugin_name, force)

    print(f"\n{'=' * 60}")
    print("✓ Plugin project initialized successfully!")
    print(f"{'=' * 60}")
    print("\nNext steps:")
    print(f"  1. cd {project_path}")
    print("  2. Edit .claude-plugin/plugin.json with plugin details")
    print("  3. Create skills in skills/ directory")
    print("  4. Create commands in commands/ directory")
    print(f"  5. Validate: /abstract:validate-plugin {plugin_name}")
    print("  6. Test: make test")
    print(f"{'=' * 60}\n")


def main() -> None:
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Initialize Claude Code plugin project"
    )
    parser.add_argument(
        "plugin_name",
        help="Name of the plugin",
    )
    parser.add_argument(
        "--path",
        type=Path,
        help="Project path (default: ./plugins/<plugin_name>)",
    )
    parser.add_argument(
        "--author",
        default="Your Name",
        help="Author name",
    )
    parser.add_argument(
        "--email",
        default="you@example.com",
        help="Author email",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force overwrite without prompting",
    )

    args = parser.parse_args()

    # Default path
    if args.path:
        project_path = args.path.resolve()
    else:
        project_path = Path.cwd() / "plugins" / args.plugin_name

    try:
        validate_project_name(args.plugin_name)
    except ValueError as err:
        sys.exit(f"error: {err}")

    # Create directory if it doesn't exist
    project_path.mkdir(parents=True, exist_ok=True)

    # Initialize plugin project
    initialize_plugin_project(
        project_path=project_path,
        plugin_name=args.plugin_name,
        author=args.author,
        email=args.email,
        force=args.force,
    )


if __name__ == "__main__":
    main()
