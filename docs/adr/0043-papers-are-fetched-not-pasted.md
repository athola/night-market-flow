# ADR-0043: Papers Are Fetched, Not Pasted

**Date**: 2026-12-28
**Status**: Accepted
**Deciders**: Night Market Flow maintainers
**Related**: `plugins/tome/src/tome/channels/paper.py`,
`plugins/tome/src/tome/channels/paper_html.py`, ADR-0042 (the papers it was
tried on)

## Context

A person downloaded ten papers and pasted their text into a session,
because the session had reported arXiv as unreachable.

It was reachable. The recorded error was `Could not resolve host:
arxiv.org`. Name lookup on that machine stalls for five to nine seconds at
a time, for every host at once, and then works. The session tried once per
paper, wrote "do not retry" in its notes, and asked for files.

`tome` could find where a paper was and had nothing that read one. Its
agent was told to download PDFs with WebFetch, which returns a summary and
cannot retry.

## Decision

1. **One command reads a named paper.** `python -m tome.channels.fetch
   paper` takes arXiv IDs and links, PMC IDs, DOIs, a paper's own page, a
   PDF address, or an exact title. It saves Markdown and prints the path
   and the line each section starts on.
2. **HTML before PDF.** arXiv's HTML keeps the TeX of each equation and the
   cells of each table. The PDF is the fallback, read with `pdftotext` when
   it is installed and handed over as a file when it is not.
3. **A failure says which kind it is.** `network` and `waiting` mean run it
   again. `blocked`, `not_found` and `no_open_copy` mean look elsewhere.
   Only the last leads to asking a person.
4. **It keeps to each site's rules.** Requests to a host are spaced across
   runs, and a paper already saved is not fetched again.
5. **The text is marked as outside material.** It is saved between boundary
   markers. Text a person could not see is dropped, and a hidden passage of
   three words or more is reported.

6. **A hook says so when a prompt names a paper.** It gives the command for
   up to ten papers. A longer list is a bibliography. It ignores pasted
   blocks and every other prompt.

A new session with the plugin and without the hook was given an arXiv link
and a question about one table. It called WebFetch, was refused, and asked
for the paper to be pasted. With the hook it fetched the paper and gave the
right cell, 38.7%. That is one run of each, with WebFetch not permitted.
With WebFetch permitted and no hook, one session answered the same question
correctly from its summaries. The hook matters when WebFetch is refused or
fails, and when a question needs more of the paper than a summary keeps.

## What the sites allow

Read on 2026-12-28.

| Site | Rule | What this does |
|------|------|----------------|
| [arxiv.org][robots] | `/html` and `/pdf` allowed, `/e-print` and `/src` disallowed, `Crawl-delay: 15`, no "indiscriminate automated downloads" | HTML or PDF of a named paper, 15 seconds apart, never the TeX source |
| [arXiv API][tou] | One request every three seconds, one connection | Used for titles only |
| [PMC][pmc] | Automated reading through its own services only | The BioC service, never an article page |
| OpenReview, bioRxiv, ACM | Answered 403 or 429 | Reported as `blocked`, then another open copy is sought |

[robots]: https://arxiv.org/robots.txt
[tou]: https://info.arxiv.org/help/api/tou.html
[pmc]: https://pmc.ncbi.nlm.nih.gov/tools/developers/

The files for the comparison below were downloaded three seconds apart,
before the 15-second rule had been read.

## What it found on the ten pasted papers

Each paper was fetched and compared with the text the person had pasted
from its PDF. The measure is the share of the decimal numbers in the paste
that also appear in the fetched text.

| Papers | arXiv HTML | PDF text |
|--------|-----------|----------|
| Eight of the ten | 91 to 100% | 96 to 100% |
| Two with results in chart pictures | 44% and 47% | 98% and 100% |

The missing numbers are chart labels. The report counts the pictures and
names `--pdf`. In the HTML every table number stays under its column
heading, which pasted PDF text had lost.

Seven of 22 downloads failed twice and worked on the third try.

Reading the results by eye found seven faults that the first tests had
missed. One raised a hidden-text alarm over 311 invisible spacers that
LaTeX uses to line up a table.

Tried once each on other sources: a 2001 arXiv paper with no HTML, PMLR,
NeurIPS, ACL, PMC, a Nature DOI (read from PMC) and a bioRxiv DOI (read
from a repository copy) were read. An ACM DOI was `blocked`.

## Considered and not built

| Idea | Why not |
|------|---------|
| Use an existing server such as [paper-search-mcp][psm] | It covers more sources and returns PDFs, so equations and tables would still be lost. It adds a service to install and trust |
| Read a third-party text mirror (`arxiv-txt.org`, alphaXiv) | Another party could change the text, and arXiv serves its own HTML |
| Read the TeX source | `robots.txt` disallows it |
| Convert PDFs with a model (docling, marker) | Large installs for a fallback path. [A benchmark of over 20 parsers][bench] found large differences on formulas, so no choice is safe by default |
| Fetch every search result | arXiv forbids harvesting |
| A hook that fetches any linked paper | It would download papers nobody asked to read. The hook built only names the command |

[psm]: https://github.com/openags/paper-search-mcp
[bench]: https://arxiv.org/abs/2512.09874

## Limits

- arXiv's own team puts clean conversions near [75% of papers][html]. A page
  with fewer than 250 words falls back to the PDF. A page that is wrong in
  one section does not, though marked conversion errors are counted.
- Hidden text is recognized by its styling in HTML. Nothing recognizes it in
  a PDF, and [PDF tools extract it][inject]. The report says so.
- PMC's service flattens tables.
- A title is looked up on arXiv only, and must match exactly.
- Two sessions that start in the same instant can send arXiv two requests
  closer than 15 seconds, once.
- The name-lookup fault is on the machine and is not fixed by this.

[html]: https://arxiv.org/abs/2605.16562
[inject]: https://arxiv.org/abs/2509.10248
