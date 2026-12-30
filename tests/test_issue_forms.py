"""GitHub offers an issue form only when it can parse it.

The task form was a YAML form saved as ``.md``. GitHub read it as a Markdown
template with an unusable header, and its options named initiatives that had
ended. A broken form raises no error anywhere: it is missing from the list.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = ROOT / ".github" / "ISSUE_TEMPLATE"
FORMS = sorted(TEMPLATES.glob("*.yml"))
FIELD_TYPES = {"markdown", "input", "textarea", "dropdown", "checkboxes"}


def test_no_form_is_saved_as_markdown() -> None:
    assert [p.name for p in TEMPLATES.glob("*.md") if "\nbody:" in p.read_text()] == []
    assert FORMS


@pytest.mark.parametrize("path", FORMS, ids=lambda p: p.name)
def test_the_form_follows_githubs_schema(path: Path) -> None:
    form = yaml.safe_load(path.read_text())
    assert form["name"] and form["description"]
    fields = form["body"]
    assert any(field["type"] != "markdown" for field in fields)
    ids = [field["id"] for field in fields if "id" in field]
    assert len(ids) == len(set(ids))
    for field in fields:
        assert field["type"] in FIELD_TYPES
        attributes = field["attributes"]
        if field["type"] == "markdown":
            continue
        assert attributes["label"]
        for text in ("description", "placeholder", "value"):
            assert isinstance(attributes.get(text, ""), str), (field["id"], text)
        if field["type"] == "dropdown":
            options = attributes["options"]
            assert all(isinstance(option, str) for option in options)
            assert len(options) == len(set(options))
            assert "None" not in options


def test_the_form_offers_every_plugin() -> None:
    form = yaml.safe_load((TEMPLATES / "task.yml").read_text())
    offered = next(f for f in form["body"] if f["id"] == "plugin")
    plugins = sorted(
        p.parent.parent.name for p in ROOT.glob("plugins/*/.claude-plugin/plugin.json")
    )
    assert offered["attributes"]["options"][:-1] == plugins
