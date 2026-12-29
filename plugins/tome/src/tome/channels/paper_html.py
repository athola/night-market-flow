"""Turn arXiv's HTML papers into Markdown.

arXiv converts TeX with LaTeXML, whose HTML keeps the TeX of each equation
and the cells of each table. Text pulled from a PDF loses both. This reads
that HTML and nothing else, with the standard library only.

Text a person would not see (white on white, zero size, not displayed) is
dropped and counted: papers have carried instructions for AI readers that
way (arXiv 2507.06185).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from html.parser import HTMLParser

_VOID = frozenset(
    [
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "source",
        "track",
        "wbr",
    ]
)
_SKIP_TAGS = frozenset(["nav", "script", "style", "button", "template", "head"])
_SKIP_CLASSES = frozenset({"ltx_pagination", "ltx_page_footer", "ltx_note_mark"})
# Ten real papers nested 24 to 33 deep. Past this, tags are ignored and their text
# is kept, so a hostile page cannot exhaust the stack.
_MAX_DEPTH = 120

# Fewer hidden words than this is layout, not a message.
_HIDDEN_WORDS = 3

_HIDDEN_STYLE = re.compile(
    r"display:none|visibility:hidden|opacity:0(?:\.0+)?(?![.\d])"
    r"|font-size:0(?:\.0+)?(?![.\d])"
)
_WHITE = re.compile(
    r"(?:^|;)(?:--ltx-fg-)?color:(?:#fff(?:fff)?(?![0-9a-f])|white|rgb\(255,255,255\))"
)
_BACKGROUND = re.compile(r"(?:--ltx-bg-color|background(?:-color)?):")


@dataclass
class _Node:
    tag: str
    attrs: dict[str, str]
    children: list[_Node | str] = field(default_factory=list)

    @property
    def classes(self) -> set[str]:
        return set(self.attrs.get("class", "").split())

    def walk(self) -> list[_Node]:
        """This node's element descendants, in document order."""
        found: list[_Node] = []
        for child in self.children:
            if isinstance(child, _Node):
                found.append(child)
                found.extend(child.walk())
        return found


class _Tree(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = _Node("root", {})
        self._open = [self.root]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if len(self._open) >= _MAX_DEPTH and tag not in _VOID:
            return
        node = _Node(tag, {k: v or "" for k, v in attrs})
        self._open[-1].children.append(node)
        if tag not in _VOID:
            self._open.append(node)

    def handle_endtag(self, tag: str) -> None:
        for depth in range(len(self._open) - 1, 0, -1):
            if self._open[depth].tag == tag:
                del self._open[depth:]
                return

    def handle_data(self, data: str) -> None:
        self._open[-1].children.append(data)


@dataclass(frozen=True)
class Page:
    """A converted paper."""

    title: str
    markdown: str
    hidden: int
    errors: int
    pictures: int = 0

    @property
    def words(self) -> int:
        """Words of converted text, the measure of a usable conversion."""
        return len(self.markdown.split())


def strip_invisible(text: str) -> str:
    """Remove format characters: zero-width, bidirectional and tag codes."""
    return "".join(c for c in text if unicodedata.category(c) != "Cf")


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


class _Writer:
    """Render the tree. ``dark`` tracks a background set by an ancestor."""

    def __init__(self) -> None:
        self.hidden = 0
        self.pictures = 0
        self.title = ""

    def _drop(self, node: _Node) -> str:
        """Leave hidden text out, counting it only when it says something.

        LaTeX hides numbers to align columns, 311 of them in one paper.
        """
        words = re.findall(r"[^\W\d_]{2,}", self.inner(node, dark=True))
        self.hidden += len(words) >= _HIDDEN_WORDS
        return ""

    def _is_hidden(self, node: _Node, dark: bool) -> bool:
        style = re.sub(r"\s+", "", node.attrs.get("style", "")).lower()
        if "hidden" in node.attrs or _HIDDEN_STYLE.search(style):
            return True
        return bool(_WHITE.search(style)) and not (dark or _BACKGROUND.search(style))

    def inner(self, node: _Node, dark: bool = False, tex: bool = False) -> str:
        style = re.sub(r"\s+", "", node.attrs.get("style", "")).lower()
        dark = dark or bool(_BACKGROUND.search(style))
        return "".join(
            # A line break in the source is a space, never a paragraph.
            re.sub(r"\s+", " ", c) if isinstance(c, str) else self.render(c, dark, tex)
            for c in node.children
        )

    def render(  # noqa: PLR0911 - one return per kind of element
        self, node: _Node, dark: bool = False, tex: bool = False
    ) -> str:
        """Markdown for one element. ``tex`` leaves equations undelimited."""
        classes = node.classes
        if node.tag in _SKIP_TAGS or classes & _SKIP_CLASSES:
            return ""
        if self._is_hidden(node, dark):
            return self._drop(node)
        if node.tag == "math":
            source = _squash(node.attrs.get("alttext", ""))
            if tex:
                return source
            block = node.attrs.get("display") == "block"
            return f"\n\n$${source}$$\n\n" if block else f"${source}$"
        if node.tag == "svg":
            self.pictures += 1
            return "\n\n[diagram: see the paper]\n\n"
        if node.tag == "img":
            alt = _squash(node.attrs.get("alt", ""))
            if alt == "[Uncaptioned image]":  # an icon beside text
                return ""
            self.pictures += 1
            known = alt and not alt.lower().startswith("refer to caption")
            return f"[figure: {alt}]" if known else "[figure: see the paper]"
        if node.tag == "br":
            return " "
        if classes & {"ltx_eqn_table", "ltx_equationgroup"}:
            return self._equations(node, dark)
        if "ltx_tabular" in classes or node.tag == "table":
            return self._table(node, dark)
        if node.tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            return self._heading(node, dark)
        text = self.inner(node, dark, tex)
        if "ltx_note_content" in classes:
            note = _squash(text)
            return "" if note.startswith("footnotemark") else f" (footnote: {note})"
        if "ltx_listingline" in classes:
            return f"\n    {_squash(text)}"
        if node.tag == "li" or "ltx_item" in classes:
            return f"\n\n- {_squash_blocks(text)}\n\n"
        if node.tag == "a":
            href = node.attrs.get("href", "")
            shown = _squash(text)
            if href.startswith("https://") and shown and "arxiv.org/html" not in href:
                return text if href in shown else f"[{shown}]({href})"
            return text
        if node.tag == "sup":
            return f"^{_squash(text)}" if _squash(text) else ""
        if "ltx_font_bold" in classes and not tex and _squash(text):
            plain = "\n" not in text.strip() and "**" not in text
            return f"**{text.strip()}**" if plain else text
        if "ltx_personname" in classes:
            return f"{_squash(text)}; "
        if node.tag in {"p", "div", "section", "article", "figure", "figcaption"}:
            return f"\n\n{text}\n\n"
        if "ltx_bibblock" in classes:
            return f"{text} "
        return text

    def _heading(self, node: _Node, dark: bool) -> str:
        title = _squash(self.inner(node, dark)).replace("**", "")
        if not title:
            return ""
        classes = node.classes
        if "ltx_title_document" in classes:
            level = 1
            self.title = self.title or title
        elif classes & {"ltx_title_abstract", "ltx_title_bibliography"}:
            level = 2
        elif any(c.startswith("ltx_title_theorem") for c in classes):
            return f"\n\n**{title}** "
        else:
            level = int(node.tag[1])
        return f"\n\n{'#' * level} {title}\n\n"

    def _equations(self, node: _Node, dark: bool) -> str:
        out = []
        for row in (n for n in node.walk() if n.tag == "tr"):
            tags = [n for n in row.walk() if "ltx_tag" in n.classes]
            number = _squash("".join(self.inner(t, dark) for t in tags[:1]))
            body = _squash(self.inner(row, dark, tex=True))
            if number and body.endswith(number):
                body = body[: -len(number)].strip()
            elif number and body.startswith(number):
                body = body[len(number) :].strip()
            if body:
                out.append(f"$${body}$$ {number}".strip())
        return "\n\n" + "\n\n".join(out) + "\n\n"

    def _table(self, node: _Node, dark: bool) -> str:
        """A pipe table, with spanned cells left blank so columns line up."""
        grid: list[list[str]] = []
        carried: dict[int, int] = {}  # column -> rows still covered from above
        for row in _own_rows(node):
            cells: list[str] = []
            pending = [
                c
                for c in row.children
                if isinstance(c, _Node)
                and (c.tag in {"td", "th"} or "ltx_td" in c.classes)
            ]
            while pending or carried.get(len(cells), 0):
                column = len(cells)
                if carried.get(column, 0):
                    carried[column] -= 1
                    cells.append("")
                    continue
                cell = pending.pop(0)
                text = _squash(self.render_cell(cell, dark)).replace("|", "\\|")
                wide = _span(cell, "colspan")
                tall = _span(cell, "rowspan")
                for offset in range(wide):
                    cells.append(text if offset == 0 else "")
                    if tall > 1:
                        carried[column + offset] = tall - 1
            if cells:
                grid.append(cells)
        if not any(any(c for c in row) for row in grid):
            return ""
        if len(grid) == 1 and len(grid[0]) == 1:  # a layout box, not a table
            return f"\n\n{grid[0][0]}\n\n"
        width = max(len(r) for r in grid)
        lines = ["| " + " | ".join(r + [""] * (width - len(r))) + " |" for r in grid]
        lines.insert(1, "|" + " --- |" * width)
        return "\n\n" + "\n".join(lines) + "\n\n"

    def render_cell(self, cell: _Node, dark: bool) -> str:
        """A cell's text. Its own hiding style applies like any element's."""
        if self._is_hidden(cell, dark):
            return self._drop(cell)
        return self.inner(cell, dark)


def _span(cell: _Node, name: str) -> int:
    value = cell.attrs.get(name, "1")
    # A page can claim any span. No real table is this wide or tall.
    return min(int(value), 200) if value.isascii() and value.isdigit() else 1


def _own_rows(table: _Node) -> list[_Node]:
    """The table's rows, without the rows of a table inside a cell."""
    rows: list[_Node] = []
    for child in table.children:
        if not isinstance(child, _Node):
            continue
        if child.tag == "tr" or "ltx_tr" in child.classes:
            rows.append(child)
        elif child.tag != "table":
            rows.extend(_own_rows(child))
    return rows


def _squash_blocks(text: str) -> str:
    """Join an item's paragraphs so the bullet stays one item."""
    parts = [p for p in re.split(r"\n\s*\n", text) if p.strip()]
    return " ".join(_squash(p) for p in parts)


def _tidy(text: str) -> str:
    out = []
    for block in re.split(r"\n[ \t]*\n", text):
        keep_lines = block.lstrip("\n").startswith(("|", "    "))
        out.append(block.strip("\n") if keep_lines else _squash(block))
    return "\n\n".join(b for b in out if b.strip()) + "\n"


def latexml_to_markdown(html_text: str) -> Page:
    """Convert one arXiv HTML page. A page with no article gives no words."""
    tree = _Tree()
    tree.feed(html_text)
    tree.close()
    everything = tree.root.walk()
    article = next((n for n in everything if "ltx_document" in n.classes), None)
    if article is None:
        return Page("", "", 0, 0)
    writer = _Writer()
    markdown = strip_invisible(_tidy(writer.render(article)))
    head = next((n for n in everything if n.tag == "title"), None)
    title = strip_invisible(writer.title)
    if not title and head is not None:
        plain = "".join(c for c in head.children if isinstance(c, str))
        title = re.sub(r"^\[[^\]]+\]\s*", "", _squash(plain))
        # Without a title of its own, a page is named after its first section.
        if re.search(rf"^#+ {re.escape(title)}$", markdown, re.MULTILINE):
            title = ""
    errors = sum("ltx_ERROR" in n.classes for n in everything)
    return Page(title, markdown, writer.hidden, errors, writer.pictures)
