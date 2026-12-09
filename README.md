# HTML Accessibility Quick Audit

A small command-line prototype that parses one or more HTML files with BeautifulSoup and reports:

- Images with no `alt` attribute.
- Images with `alt=""` for human review. Empty alt text can be correct for decorative images.
- Links without an accessible name, including links with no visible text, label, or named image.
- Links nested inside other links, which are invalid HTML.
- Pages with no `<title>` element or an empty title.

Findings include the source line and column when available, a short HTML snippet, and a suggested next step. Python's built-in `html.parser` is used through BeautifulSoup so malformed markup is handled on a best-effort basis.

## Setup

```bash
python -m pip install -r requirements.txt
```

## Usage

```bash
python audit.py page.html another-page.html
python audit.py ./pages/*.html --format json --output report.json
```

## Scoring

The prototype uses an explicit, adjustable default rule because no numeric scoring weights were included in the request:

```text
score = max(0, 100 - missing_alt × 10 - empty_link × 5 - missing_title × 10)
```

Each page receives its own score. The overall score applies the same formula to the aggregate findings across the supplied pages. Penalties can be changed with `--missing-alt-penalty`, `--empty-link-penalty`, `--missing-title-penalty`, and `--empty-alt-penalty`. Empty-alt images are counted for review but have a default penalty of zero because `alt=""` is often the correct treatment for decorative images.

The score is a quick triage aid, not a WCAG conformance result. The accessible-name check covers common text, ARIA label, image-alt, SVG-title, and title-attribute cases; it is not a complete browser accessibility tree implementation.
