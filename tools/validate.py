#!/usr/bin/env python3
"""Validate the webbook metadata and generated site.

The validator deliberately uses only Python's standard library. It understands
only the small, documented YAML subset used by this repository; Zola remains
the authoritative YAML parser during a build.
"""

from __future__ import annotations

import argparse
import ast
import re
import string
import sys
import tomllib
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parents[1]
LABELS_FILE = ROOT / "data" / "labels.yml"
DIAGRAMS_FILE = ROOT / "data" / "diagrams.yml"
INDEX_FILE = ROOT / "data" / "index.yml"
PUBLIC = ROOT / "public"


class Validation:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.notes: list[str] = []

    def check(self, condition: bool, message: str) -> None:
        if not condition:
            self.errors.append(message)

    def note(self, message: str) -> None:
        self.notes.append(message)


def scalar(value: str):
    value = value.strip()
    if value in {"true", "false"}:
        return value == "true"
    if value.startswith(("\"", "'", "[")):
        try:
            return ast.literal_eval(value)
        except (ValueError, SyntaxError):
            return value.strip("\"'")
    return value


def parse_mapping_section(path: Path, section: str) -> dict[str, dict[str, object]]:
    """Parse a two-level YAML mapping with scalar properties."""
    result: dict[str, dict[str, object]] = {}
    active = False
    current: str | None = None
    current_property: str | None = None
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if not raw.startswith(" "):
            active = raw == f"{section}:"
            current = None
            current_property = None
            continue
        if not active:
            continue
        key_match = re.fullmatch(r"  ([^ :][^:]*):", raw)
        if key_match:
            current = key_match.group(1)
            current_property = None
            if current in result:
                raise ValueError(f"{path}:{number}: duplicate key {current}")
            result[current] = {}
            continue
        property_match = re.fullmatch(r"    ([A-Za-z_][\w-]*):(?: (.*))?", raw)
        if property_match and current:
            current_property = property_match.group(1)
            value = property_match.group(2) or ""
            result[current][current_property] = [] if not value else scalar(value)
            continue
        list_match = re.fullmatch(r"      - (.*)", raw)
        if list_match and current and current_property:
            value = result[current].setdefault(current_property, [])
            if isinstance(value, list):
                value.append(scalar(list_match.group(1)))
    return result


def parse_aliases(path: Path) -> dict[str, str]:
    aliases: dict[str, str] = {}
    active = False
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not raw.startswith(" "):
            active = raw == "aliases:"
            continue
        if not active:
            continue
        match = re.fullmatch(r'  (?:"([^"]+)"|(.+)): ([^ ]+)', raw)
        if match:
            quoted, plain, new = match.groups()
            old = quoted or plain
            if old in aliases:
                raise ValueError(f"{path}:{number}: duplicate alias {old}")
            aliases[old] = new
    return aliases


def math_segments(text: str):
    index = 0
    while index < len(text):
        if text.startswith("$$", index):
            delimiter = "$$"
        elif text[index] == "$":
            delimiter = "$"
        else:
            index += 1
            continue
        end = text.find(delimiter, index + len(delimiter))
        if end < 0:
            yield index, None
            return
        yield index, text[index + len(delimiter) : end]
        index = end + len(delimiter)


def validate_math_source(validation: Validation) -> None:
    escapable = set(string.punctuation)
    for path in (ROOT / "content").rglob("*.md"):
        text = path.read_text(encoding="utf-8")
        for offset, body in math_segments(text):
            location = f"{path.relative_to(ROOT)}:{text.count(chr(10), 0, offset)+1}"
            validation.check(body is not None, f"{location}: unclosed math delimiter")
            if body is None:
                continue
            validation.check("_" not in body, f"{location}: raw underscore can be parsed as Markdown; use &#95;")
            merged_brace = re.search(r"\\(?:lbrace|rbrace)[A-Za-z]", body)
            validation.check(merged_brace is None, f"{location}: brace command is merged with the following control-word letters")
            for match in re.finditer(r"\\+", body):
                run = match.group(0)
                following = body[match.end() : match.end() + 1]
                if len(run) >= 2:
                    validation.check(len(run) % 2 == 0, f"{location}: TeX backslash run must be doubled for Markdown")
                elif following in escapable:
                    validation.check(False, f"{location}: TeX backslash before punctuation must be doubled")


def validate_index(validation: Validation) -> None:
    markdown = "\n".join(path.read_text(encoding="utf-8") for path in (ROOT / "content").rglob("*.md"))
    content_anchors = re.findall(r'<book\.index\s+anchor="([^"]+)"', markdown)
    data_anchors = re.findall(r"^\s+anchor: (idx-[a-z0-9-]+)$", INDEX_FILE.read_text(encoding="utf-8"), re.MULTILINE)
    validation.check(len(content_anchors) == len(set(content_anchors)), "duplicate inline index anchors")
    validation.check(len(data_anchors) == len(set(data_anchors)), "duplicate index data anchors")
    validation.check(set(content_anchors) == set(data_anchors), f"index mismatch: data-only={sorted(set(data_anchors)-set(content_anchors))}, content-only={sorted(set(content_anchors)-set(data_anchors))}")
    validation.note(f"Index: {len(content_anchors)} checked occurrences")


def validate_diagrams(validation: Validation) -> None:
    diagrams = parse_mapping_section(DIAGRAMS_FILE, "diagrams")
    markdown = "\n".join(path.read_text(encoding="utf-8") for path in (ROOT / "content").rglob("*.md"))
    used = set(re.findall(r'<book\.diagram\s+id="([^"]+)"', markdown))
    validation.check(used == set(diagrams), f"diagram registry mismatch: data-only={sorted(set(diagrams)-used)}, content-only={sorted(used-set(diagrams))}")
    for diagram, item in diagrams.items():
        source = ROOT / "diagrams" / "src" / f"{diagram}.tex"
        output = ROOT / "static" / str(item.get("src", "")).lstrip("/")
        validation.check(source.is_file(), f"missing TikZ source: {source.relative_to(ROOT)}")
        validation.check(output.is_file(), f"missing generated SVG: {output.relative_to(ROOT)}")
        width = str(item.get("width", ""))
        validation.check(width.endswith("em"), f"{diagram}: display width must use em units")
        if output.is_file() and width.endswith("em"):
            svg = output.read_text(encoding="utf-8")
            validation.check("<pageSet>" not in svg, f"{diagram}: multipage SVG is not browser-renderable")
            validation.check("<path" in svg or "<use" in svg, f"{diagram}: generated SVG has no visible geometry")
            intrinsic = re.search(r'<svg[^>]+width="([0-9.]+)pt"', svg)
            if intrinsic:
                expected_width = float(intrinsic.group(1)) / 10.0
                validation.check(abs(float(width[:-2]) - expected_width) < 0.02, f"{diagram}: width {width} does not match its 10pt TikZ scale ({expected_width:.2f}em)")
        validation.check(bool(item.get("alt")), f"{diagram}: missing alt text")
        validation.check(bool(item.get("description")), f"{diagram}: missing structured description")
    validation.note(f"Diagrams: {len(diagrams)} sources, assets, and descriptions")


class DocumentIDs(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.ids: list[str] = []
        self.links: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if attributes.get("id"):
            self.ids.append(attributes["id"] or "")
        href = attributes.get("href")
        if tag == "a" and href:
            self.links.append(href)


def public_target(url_path: str) -> Path:
    clean = unquote(url_path).lstrip("/")
    candidate = PUBLIC / clean
    if candidate.suffix:
        return candidate
    return candidate / "index.html" if clean else PUBLIC / "index.html"


def validate_public(validation: Validation) -> None:
    if not PUBLIC.is_dir():
        validation.check(False, "public/ is missing; run `zola build` before validation")
        return
    html_files = list(PUBLIC.rglob("*.html"))
    parsed: dict[Path, DocumentIDs] = {}
    for path in html_files:
        text = path.read_text(encoding="utf-8")
        document = DocumentIDs()
        document.feed(text)
        parsed[path] = document
        duplicates = sorted(item for item, count in Counter(document.ids).items() if count > 1)
        validation.check(not duplicates, f"{path.relative_to(ROOT)}: duplicate HTML IDs {duplicates}")
        validation.check("{%" not in text and "{{" not in text, f"{path.relative_to(ROOT)}: unrendered Tera syntax")
        validation.check(r"\begin{tikz" not in text, f"{path.relative_to(ROOT)}: unconverted TikZ")

    with (ROOT / "zola.toml").open("rb") as config_file:
        base_url = urlparse(tomllib.load(config_file)["base_url"])
    local_hosts = {"", base_url.hostname}
    base_path = base_url.path.rstrip("/") + "/"
    for source, document in parsed.items():
        for href in document.links:
            parsed_url = urlparse(href)
            if parsed_url.scheme not in {"", "http", "https"} or (parsed_url.hostname or "") not in local_hosts:
                continue
            path = parsed_url.path
            if parsed_url.hostname == base_url.hostname:
                if not path.startswith(base_path):
                    continue
                path = path.removeprefix(base_path)
                target = public_target(path)
            else:
                target = source if not path else public_target(path.removeprefix(base_path))
            validation.check(target.exists(), f"{source.relative_to(ROOT)}: broken local link {href}")
            if parsed_url.fragment and target in parsed:
                fragment = unquote(parsed_url.fragment)
                validation.check(fragment in parsed[target].ids, f"{source.relative_to(ROOT)}: missing fragment in {href}")
    validation.note(f"Generated HTML: {len(html_files)} documents with unique IDs and valid local links")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-public", action="store_true", help="do not inspect public/ output")
    args = parser.parse_args()
    validation = Validation()

    try:
        labels = parse_mapping_section(LABELS_FILE, "labels")
        aliases = parse_aliases(LABELS_FILE)
    except ValueError as error:
        validation.errors.append(str(error))
        labels, aliases = {}, {}

    required = {"type", "number", "path", "anchor", "available", "aliases"}
    for label, item in labels.items():
        missing = required - set(item)
        validation.check(not missing, f"{label}: missing registry fields {sorted(missing)}")
    for old, new in aliases.items():
        validation.check(new in labels, f"alias {old} targets unknown label {new}")
        if new in labels:
            validation.check(old in labels[new].get("aliases", []), f"alias {old} is not listed on {new}")

    validate_math_source(validation)
    validate_index(validation)
    validate_diagrams(validation)
    if not args.skip_public:
        validate_public(validation)

    for note in validation.notes:
        print(f"ok: {note}")
    if validation.errors:
        for error in validation.errors:
            print(f"error: {error}", file=sys.stderr)
        print(f"validation failed with {len(validation.errors)} error(s)", file=sys.stderr)
        return 1
    print("validation passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
