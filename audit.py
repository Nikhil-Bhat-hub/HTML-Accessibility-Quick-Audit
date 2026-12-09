#!/usr/bin/env python3
"""Quick accessibility audit for one or more HTML files."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup, Tag


DEFAULT_PENALTIES = {
    "missing_alt": 10,
    "empty_link": 5,
    "missing_title": 10,
    # Empty alt text is often correct for decorative images, so it is review-only by default.
    "empty_alt": 0,
}


def compact_html(tag: Tag | None, limit: int = 240) -> str | None:
    if tag is None:
        return None
    markup = str(tag).replace("\n", " ").strip()
    if len(markup) > limit:
        return markup[: limit - 1] + "…"
    return markup


def location(tag: Tag | None) -> dict[str, int] | None:
    if tag is None or tag.sourceline is None:
        return None
    result = {"line": int(tag.sourceline)}
    if tag.sourcepos is not None:
        result["column"] = int(tag.sourcepos) + 1
    return result


def has_accessible_name(link: Tag, soup: BeautifulSoup) -> bool:
    aria_label = link.get("aria-label")
    if isinstance(aria_label, str) and aria_label.strip():
        return True

    labelled_by = link.get("aria-labelledby")
    if isinstance(labelled_by, str) and labelled_by.strip():
        referenced_text = " ".join(
            ref.get_text(" ", strip=True)
            for identifier in labelled_by.split()
            if (ref := soup.find(id=identifier)) is not None
        )
        if referenced_text.strip():
            return True

    if link.get_text(" ", strip=True):
        return True

    for image in link.find_all("img"):
        alt = image.get("alt")
        if isinstance(alt, str) and alt.strip():
            return True

    for svg_title in link.select("svg title"):
        if svg_title.get_text(" ", strip=True):
            return True

    title = link.get("title")
    return isinstance(title, str) and bool(title.strip())


def finding(kind: str, message: str, tag: Tag | None, **extra: Any) -> dict[str, Any]:
    return {
        "type": kind,
        "message": message,
        "location": location(tag),
        "element": compact_html(tag),
        **extra,
    }


def count_findings(issues: list[dict[str, Any]]) -> dict[str, int]:
    counts = {name: 0 for name in (*DEFAULT_PENALTIES, "nested_link")}
    for issue in issues:
        counts[issue["type"]] = counts.get(issue["type"], 0) + 1
    return counts


def score_for(counts: dict[str, int], penalties: dict[str, int]) -> int:
    deductions = sum(counts.get(kind, 0) * amount for kind, amount in penalties.items())
    return max(0, 100 - deductions)


def audit_html(name: str, source: str, penalties: dict[str, int]) -> dict[str, Any]:
    soup = BeautifulSoup(source, "html.parser")
    issues: list[dict[str, Any]] = []

    for image in soup.find_all("img"):
        if not image.has_attr("alt"):
            issues.append(
                finding(
                    "missing_alt",
                    "Image has no alt attribute.",
                    image,
                    note="Add useful alternative text, or alt=\"\" when the image is decorative.",
                )
            )
        elif str(image.get("alt", "")).strip() == "":
            issues.append(
                finding(
                    "empty_alt",
                    "Image has an empty alt attribute; confirm it is decorative.",
                    image,
                    note="Empty alt text is appropriate for decorative images and is not penalized by default.",
                )
            )

    anchors = soup.find_all("a", href=True)
    for link in anchors:
        if not has_accessible_name(link, soup):
            issues.append(
                finding(
                    "empty_link",
                    "Link has no accessible name.",
                    link,
                    note="Add visible text or an accessible name such as aria-label.",
                )
            )

        if link.find_parent("a", href=True) is not None:
            issues.append(
                finding(
                    "nested_link",
                    "Link is nested inside another link, which is invalid HTML.",
                    link,
                    note="Restructure the markup so links are not nested.",
                )
            )

    title = soup.find("title")
    if title is None or not title.get_text(" ", strip=True):
        location_tag = title or soup.head
        issues.append(
            finding(
                "missing_title",
                "Page has no title element or its title text is empty.",
                location_tag,
                note="Add a concise, descriptive title inside the document head.",
            )
        )

    counts = count_findings(issues)
    return {
        "file": name,
        "title": title.get_text(" ", strip=True) if title else None,
        "score": score_for(counts, penalties),
        "counts": counts,
        "issues": issues,
    }


def audit_file(path: Path, penalties: dict[str, int]) -> dict[str, Any]:
    source = path.read_text(encoding="utf-8-sig", errors="replace")
    return audit_html(str(path), source, penalties)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Audit HTML files for missing image alt attributes, empty links, and missing page titles."
    )
    parser.add_argument("files", nargs="+", type=Path, help="HTML file paths to audit")
    parser.add_argument("--format", choices=("text", "json"), default="text", help="Report format")
    parser.add_argument("--output", type=Path, help="Write the report to this path instead of stdout")
    parser.add_argument("--missing-alt-penalty", type=int, default=DEFAULT_PENALTIES["missing_alt"])
    parser.add_argument("--empty-link-penalty", type=int, default=DEFAULT_PENALTIES["empty_link"])
    parser.add_argument("--missing-title-penalty", type=int, default=DEFAULT_PENALTIES["missing_title"])
    parser.add_argument(
        "--empty-alt-penalty",
        type=int,
        default=DEFAULT_PENALTIES["empty_alt"],
        help="Penalty for empty alt text; defaults to 0 because it can be correct for decorative images",
    )
    return parser


def render_text(report: dict[str, Any]) -> str:
    lines = ["HTML Accessibility Quick Audit", "=" * 30]
    for page in report["pages"]:
        lines.extend(
            [
                "",
                f"{page['file']}  |  score: {page['score']}/100",
                f"  title: {page['title'] or '(missing)'}",
                "  counts: "
                + ", ".join(f"{name}={count}" for name, count in page["counts"].items()),
            ]
        )
        if not page["issues"]:
            lines.append("  No findings.")
        for issue in page["issues"]:
            loc = issue["location"]
            where = f"line {loc['line']}" if loc else "location unavailable"
            if loc and "column" in loc:
                where += f", column {loc['column']}"
            lines.append(f"  - {issue['type']} ({where}): {issue['message']}")
            if issue["element"]:
                lines.append(f"    {issue['element']}")
            if issue.get("note"):
                lines.append(f"    Note: {issue['note']}")

    overall = report["overall"]
    lines.extend(
        [
            "",
            f"Overall score: {overall['score']}/100 across {overall['pages_audited']} page(s)",
            "Overall counts: " + ", ".join(f"{name}={count}" for name, count in overall["counts"].items()),
        ]
    )
    if report["errors"]:
        lines.append("Errors:")
        lines.extend(f"  - {error}" for error in report["errors"])
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    penalties = {
        "missing_alt": args.missing_alt_penalty,
        "empty_link": args.empty_link_penalty,
        "missing_title": args.missing_title_penalty,
        "empty_alt": args.empty_alt_penalty,
    }
    if any(value < 0 for value in penalties.values()):
        build_parser().error("penalties must be zero or greater")

    pages = []
    errors = []
    for path in args.files:
        try:
            pages.append(audit_file(path, penalties))
        except OSError as error:
            errors.append(f"{path}: {error}")

    overall_counts = count_findings([issue for page in pages for issue in page["issues"]])
    report = {
        "scoring": {
            "base_score": 100,
            "formula": "max(0, 100 - sum(issue_count * penalty_points))",
            "penalties": penalties,
            "note": "The overall score aggregates findings across all audited pages and is capped at 0.",
        },
        "overall": {
            "score": score_for(overall_counts, penalties),
            "pages_audited": len(pages),
            "counts": overall_counts,
        },
        "pages": pages,
        "errors": errors,
    }
    rendered = json.dumps(report, indent=2, ensure_ascii=False) if args.format == "json" else render_text(report)
    if args.output:
        args.output.write_text(rendered + "\n", encoding="utf-8")
    else:
        print(rendered)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
