---
name: markdown-formatting
description: Enforces markdown line-wrap and structure rules for clean git diffs. Use when writing or editing any committed markdown documentation or skill file.
globs: "**/*.md"
alwaysApply: false
category: cross-plugin-patterns
tags:
  - markdown
  - formatting
  - documentation
  - line-wrapping
  - style
tools: []
complexity: low
estimated_tokens: 1900
progressive_loading: true
modules:
  - modules/wrapping-rules.md
dependencies: []
---
# Markdown Formatting Conventions

## When To Use

- Writing or editing any markdown documentation
- Reviewing prose for line-wrapping compliance
- Generating markdown from plugins (scribe, sanctum, etc.)

## When NOT To Use

- Editing code blocks, tables, or frontmatter (these have
  their own formatting rules)
- Quick scratch notes that will not be committed

These conventions apply to all markdown documentation generated
or modified by any plugin. The goal: produce prose that creates
clean, reviewable git diffs and reads well on mobile devices.

## Quick Reference

When writing or editing markdown prose:

1. **Wrap prose at 80 chars** using hybrid wrapping (prefer
   sentence/clause boundaries over arbitrary word breaks).
   **Start every sentence on a new line**; never fill lines
   like a justified paragraph
2. **Blank line before and after every heading**
3. **ATX headings only** (`# Heading`, never setext underlines)
4. **Blank line before every list**
5. **Reference-style links** when inline links push lines
   beyond 80 chars
6. **Change only line breaks, blank lines, and link style**:
   keep every sentence, word, and punctuation mark, including
   short lead-in sentences before a list

## What to Wrap

Wrap these content types at 80 characters:

- Paragraphs (flowing prose text)
- Blockquote text (the content after `>`)
- List item descriptions (text after `- ` or `1. `)
- Descriptions in definition lists

This includes lines that open with a bold label (`**Label**: text`)
and list items that are a quoted string or end in a bracketed tag.
Break them like any other prose when they exceed 80 characters.

## What NOT to Wrap

Never wrap or reflow these content types. Copy existing tables,
code blocks, and heading text character for character; do not
re-pad or realign table columns:

- **Tables**: pipe-delimited rows stay on one line
- **Code blocks**: fenced (` ``` `) or indented content
- **Headings**: lines starting with `#`
- **Frontmatter**: YAML/TOML between `---` or `+++`
- **HTML blocks**: raw HTML elements
- **Link definitions**: `[id]: url` reference lines
- **Image references**: `![alt](url)` on their own line
- **Single-line list items**: short bullets that fit on one line
  (80 characters or fewer, marker included)

Everything from an opening fence to its matching closing fence is
code, even when it looks like prose, headings, or lists (an issue
template inside a shell command, for example). Do not wrap long
lines or add blank lines there. If a fence is never closed, all the
text after it is code: copy it unchanged and do not add a fence.

## Wrapping Algorithm (Summary)

Handle each prose paragraph, blockquote, and list item one
sentence at a time. Start each sentence on a new line, then:

1. If a sentence fits within 80 chars, keep it on one line
2. If a sentence exceeds 80 chars, break it at the last **clause
   boundary** (`, ` `; ` `: `) before column 80
3. If it has none there, break before a **conjunction**
   (`and ` `but ` `or `) before column 80
4. If none of the above, break at the last **word boundary**
   before column 80
5. Never break inside backtick spans, link text, or URLs

Repeat steps 2-5 on the rest of a long sentence until every line
fits. The limit is 80, not 70 or 72: a 78-character sentence stays
whole. Count list indentation and `- ` or `> ` markers toward the 80.
If a backtick span would cross column 80, move the whole span to
the next line.

Starting each sentence on its own line is only half the job: a
sentence longer than 80 characters must still be broken.
A comma, semicolon, or colon is not a reason to break a sentence
that fits. Before keeping any break inside a sentence, join its
pieces: if the result is 80 characters or fewer, use the joined line.

```markdown
WRONG (lines filled, short sentences split):
The cache is cleared on every deploy. Old entries are never read again, so no
migration is needed. When a deploy fails halfway, the previous release keeps
serving traffic until an operator confirms it.

WRONG (long sentence left whole):
When a deploy fails halfway, the previous release keeps serving traffic until an operator confirms it.

RIGHT (each sentence starts a line, only the long one is broken):
The cache is cleared on every deploy.
Old entries are never read again, so no migration is needed.
When a deploy fails halfway,
the previous release keeps serving traffic until an operator confirms it.
```

In list items, indent each new line to align with the item text.
In blockquotes, start each new line with `> `.
Never let a continuation line begin with `- `, `+ `, `* `, `# `, or
a number and period, because it would render as a new list item or
heading. Keep a dash separator at the end of the previous line.

```markdown
WRONG (new lines not indented, dash starts a line):
- [Setup guide](https://example.com/setup)
- "Run the installer once per machine, then restart the shell."
The installer needs no administrator rights.

RIGHT:
- [Setup guide](https://example.com/setup) -
  "Run the installer once per machine, then restart the shell."
  The installer needs no administrator rights.
```

See `modules/wrapping-rules.md` for the full algorithm with
examples.

## Structural Rules

### Blank Lines Around Headings

```markdown
WRONG:
Some text.
## Heading
More text.

RIGHT:
Some text.

## Heading

More text.
```

Exception: the first line of a file may be a heading without
a preceding blank line.

### ATX Headings Only

```markdown
WRONG:
Heading
=======

WRONG:
Subheading
----------

RIGHT:
# Heading

RIGHT:
## Subheading
```

### Blank Line Before Lists

This applies to every list outside code blocks, including indented
lists and lists that follow a bold label such as `**Rules:**`.

```markdown
WRONG:
Some introductory text:
- Item one
- Item two

RIGHT:
Some introductory text:

- Item one
- Item two
```

### Reference-Style Links for Long URLs

When an inline link pushes a line beyond 80 characters, use
reference-style syntax. This also applies in list items and to
relative paths with long anchors:

```markdown
WRONG (line too long):
See the [formatting guide](https://google.github.io/styleguide/docguide/style.html) for details.

RIGHT:
See the [formatting guide][fmt-guide] for details.

[fmt-guide]: https://google.github.io/styleguide/docguide/style.html
```

Place link definitions at the end of the current section or
at the end of the document. When the same URL appears multiple
times, use a single shared reference definition.

Short inline links that keep the line under 80 chars are fine:

```markdown
OK:
See [the guide](https://example.com) for details.
```

## Exit Criteria

- [ ] All prose lines in the edited file wrap at 80 characters or
  fewer, verified with `awk 'length>80' <file>` returning no
  matches on prose blocks (tables, code, headings, frontmatter
  excluded)
- [ ] Every sentence starts on its own line, and no sentence that
  fits within 80 characters is split, including in list items and
  blockquotes
- [ ] Existing tables, code blocks, and heading text are unchanged
- [ ] Every sentence of the original is still present, with no words
  or marks added, lost, or changed
- [ ] Every heading has a blank line before and after it (except
  the first line of a file), and no setext-style underline
  headings are present
- [ ] Every list is preceded by a blank line
- [ ] Continuation lines in list items are indented to the item text,
  and none begins with a list or heading marker
- [ ] Inline links that would push a line past 80 characters
  converted to reference-style syntax with the URL definition at
  the end of the section or document
