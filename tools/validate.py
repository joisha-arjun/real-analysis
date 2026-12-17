#!/usr/bin/env python3
"""Validate the checked-in webbook metadata and complete conversion.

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
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parents[1]
LABELS_FILE = ROOT / "data" / "labels.yml"
DIAGRAMS_FILE = ROOT / "data" / "diagrams.yml"
INDEX_FILE = ROOT / "data" / "index.yml"
PILOT = ROOT / "content" / "vector-spaces" / "products-and-direct-sums" / "index.md"
PILOT_PATH = "/vector-spaces/products-and-direct-sums/"
SOURCE = ROOT / "latex" / "02VecSp.tex"
PUBLIC = ROOT / "public"
DOWNLOAD_PDF = ROOT / "static" / "downloads" / "LinAlg.pdf"

NUMBERED_TYPES = {
    "theorem",
    "lemma",
    "corollary",
    "proposition",
    "definition",
    "example",
    "exercise",
    "remark",
}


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


def extract_pilot_source() -> str:
    source = SOURCE.read_text(encoding="utf-8")
    start_marker = r"\section{Products and direct sums}"
    end_marker = r"\section{Subspaces and quotients}"
    start = source.index(start_marker)
    end = source.index(end_marker, start)
    return source[start:end]


def component_calls(text: str, names: set[str] | None = None) -> list[tuple[str, str]]:
    pattern = re.compile(r'{%\s*<book\.([a-z-]+)\b[^%]*?\blabel="([^"]+)"[^%]*?%}')
    calls = pattern.findall(text)
    return [call for call in calls if names is None or call[0] in names]


def validate_source_graph(validation: Validation) -> None:
    text = "\n".join(path.read_text(encoding="utf-8") for path in sorted((ROOT / "latex").glob("0*.tex")))
    labels = re.findall(r"\\label\{([^}]+)\}", text)
    references = re.findall(r"\\ref\{([^}]+)\}", text)
    validation.check(len(labels) == len(set(labels)), "LaTeX snapshot contains duplicate labels")
    missing = sorted(set(references) - set(labels))
    validation.check(not missing, f"LaTeX snapshot has unresolved references: {missing}")
    validation.note(f"LaTeX graph: {len(labels)} labels and {len(references)} references")


def validate_pilot_structure(validation: Validation, labels: dict[str, dict[str, object]], aliases: dict[str, str]) -> None:
    source = extract_pilot_source()
    markdown = PILOT.read_text(encoding="utf-8")
    expected = {
        "definition": len(re.findall(r"\\begin\{definition\}", source)),
        "exercise": len(re.findall(r"\\begin\{exercise\}", source)),
        "proposition": len(re.findall(r"\\begin\{proposition\}", source)),
        "proof": len(re.findall(r"\\begin\{proof\}", source)),
        "diagram": len(re.findall(r"\\begin\{tikzcd\}", source)),
        "break": len(re.findall(r"\\sectionline", source)),
        "index": len(re.findall(r"\\index\{", source)),
    }
    actual = {
        kind: len(re.findall(rf"<book\.{re.escape(kind)}\b", markdown))
        for kind in ("definition", "exercise", "proposition", "proof", "diagram", "break", "index")
    }
    for kind, count in expected.items():
        validation.check(actual[kind] == count, f"Section 2.4 {kind} count: expected {count}, found {actual[kind]}")
    validation.note("Section 2.4 structure: " + ", ".join(f"{kind}={count}" for kind, count in actual.items()))

    calls = component_calls(markdown, NUMBERED_TYPES)
    seen = Counter(label for _, label in calls)
    duplicates = sorted(label for label, count in seen.items() if count != 1)
    validation.check(not duplicates, f"numbered labels used more than once: {duplicates}")

    theorem_counter = 0
    exercise_counter = 0
    for kind, label in calls:
        validation.check(label in labels, f"component uses unknown label: {label}")
        if label not in labels:
            continue
        item = labels[label]
        validation.check(item.get("type") == kind, f"{label}: component type {kind} != registry type {item.get('type')}")
        if kind == "exercise":
            exercise_counter += 1
            expected_number = f"2.4.{chr(64 + exercise_counter)}"
        else:
            theorem_counter += 1
            expected_number = f"2.4.{theorem_counter}"
        validation.check(item.get("number") == expected_number, f"{label}: expected number {expected_number}, found {item.get('number')}")

    registered_pilot = {
        label
        for label, item in labels.items()
        if item.get("path") == PILOT_PATH and item.get("type") in NUMBERED_TYPES
    }
    validation.check(set(seen) == registered_pilot, f"Section 2.4 registry/component mismatch: registry-only={sorted(registered_pilot-set(seen))}, content-only={sorted(set(seen)-registered_pilot)}")

    reference_labels = re.findall(r'<book\.ref\s+label="([^"]+)"', markdown)
    for reference in reference_labels:
        canonical = aliases.get(reference, reference)
        validation.check(canonical in labels, f"unresolved web reference: {reference}")

    label_pattern = re.compile(r"^[a-z][a-z0-9-]*(?:\.[a-z][a-z0-9-]*)+$")
    bad_semantic = sorted(label for label in labels if not label_pattern.fullmatch(label))
    validation.check(not bad_semantic, f"non-semantic registry labels: {bad_semantic}")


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


def validate_sets_structure(validation: Validation, labels: dict[str, dict[str, object]], aliases: dict[str, str]) -> None:
    source = (ROOT / "latex" / "01Sets.tex").read_text(encoding="utf-8")
    markdown_files = {
        "1.1": ROOT / "content" / "sets" / "sets-and-maps" / "index.md",
        "1.2": ROOT / "content" / "sets" / "products-coproducts-and-sets-of-maps" / "index.md",
        "1.3": ROOT / "content" / "sets" / "fun-with-diagrams" / "index.md",
        "1.4": ROOT / "content" / "sets" / "equivalence-classes" / "index.md",
    }
    markdown = "\n".join(path.read_text(encoding="utf-8") for path in markdown_files.values())
    expected = {
        "definition": len(re.findall(r"\\begin\{definition\}", source)),
        "exercise": len(re.findall(r"\\begin\{exercise\}", source)),
        "example": len(re.findall(r"\\begin\{example\}", source)),
        "proposition": len(re.findall(r"\\begin\{proposition\}", source)),
        "proof": len(re.findall(r"\\begin\{proof\}", source)),
        # Two pairs of TikZ-CD environments share one displayed SVG each, and
        # the TikZ figure contributes one additional diagram component.
        "diagram": 11,
        "index": len(re.findall(r"\\index\{", source)),
    }
    actual = {
        kind: len(re.findall(rf"<book\.{re.escape(kind)}\b", markdown))
        for kind in expected
    }
    for kind, count in expected.items():
        validation.check(actual[kind] == count, f"Chapter 1 {kind} count: expected {count}, found {actual[kind]}")

    paths = {
        "1.1": "/sets/sets-and-maps/",
        "1.2": "/sets/products-coproducts-and-sets-of-maps/",
        "1.3": "/sets/fun-with-diagrams/",
        "1.4": "/sets/equivalence-classes/",
    }
    content_labels: set[str] = set()
    for section_number, path in markdown_files.items():
        text = path.read_text(encoding="utf-8")
        theorem_counter = 0
        exercise_counter = 0
        for kind, label in component_calls(text, NUMBERED_TYPES):
            content_labels.add(label)
            validation.check(label in labels, f"Chapter 1 component uses unknown label: {label}")
            if label not in labels:
                continue
            item = labels[label]
            validation.check(item.get("type") == kind, f"{label}: component type {kind} != registry type {item.get('type')}")
            if kind == "exercise":
                exercise_counter += 1
                expected_number = f"{section_number}.{chr(64 + exercise_counter)}"
            else:
                theorem_counter += 1
                expected_number = f"{section_number}.{theorem_counter}"
            validation.check(item.get("number") == expected_number, f"{label}: expected number {expected_number}, found {item.get('number')}")
        registered = {
            label for label, item in labels.items()
            if item.get("path") == paths[section_number] and item.get("type") in NUMBERED_TYPES
        }
        used = {label for _, label in component_calls(text, NUMBERED_TYPES)}
        validation.check(used == registered, f"{section_number} registry/component mismatch: registry-only={sorted(registered-used)}, content-only={sorted(used-registered)}")

    source_aliases = set(re.findall(r"\\label\{([^}]+)\}", source)) - {"cha:Sets", "fig:1.4.equivalence"}
    for old in source_aliases:
        validation.check(old in aliases, f"Chapter 1 source label is not registered as an alias: {old}")
    validation.note("Chapter 1 structure: " + ", ".join(f"{kind}={count}" for kind, count in actual.items()))


def validate_vector_spaces_structure(
    validation: Validation,
    labels: dict[str, dict[str, object]],
    aliases: dict[str, str],
) -> None:
    source = SOURCE.read_text(encoding="utf-8")
    section_matches = list(re.finditer(r"\\section\{([^}]+)\}(?:\s*\\label\{[^}]+\})?", source))
    slugs = {
        "Fields": "fields",
        "Vector spaces": "vector-spaces",
        "Matrices": "matrices",
        "Products and direct sums": "products-and-direct-sums",
        "Subspaces and quotients": "subspaces-and-quotients",
        "Vector spaces from linear maps": "vector-spaces-from-linear-maps",
        "Bases and dimension": "bases-and-dimension",
        "Dual spaces": "dual-spaces",
        "Linear algebra in combinatorics": "linear-algebra-in-combinatorics",
    }
    types = sorted(NUMBERED_TYPES)
    totals = Counter()
    content_labels: set[str] = set()

    for index, match in enumerate(section_matches, 1):
        title = match.group(1)
        end = section_matches[index].start() if index < len(section_matches) else len(source)
        section_source = source[match.end() : end]
        path = ROOT / "content" / "vector-spaces" / slugs[title] / "index.md"
        markdown = path.read_text(encoding="utf-8")
        section_number = f"2.{index}"
        web_path = f"/vector-spaces/{slugs[title]}/"

        expected = {kind: len(re.findall(rf"\\begin\{{{kind}\}}", section_source)) for kind in types}
        expected["proof"] = len(re.findall(r"\\begin\{proof\}", section_source))
        for kind, count in expected.items():
            actual = len(re.findall(rf"<book\.{re.escape(kind)}\b", markdown))
            validation.check(actual == count, f"{section_number} {kind} count: expected {count}, found {actual}")
            totals[kind] += actual

        theorem_counter = 0
        exercise_counter = 0
        calls = component_calls(markdown, NUMBERED_TYPES)
        used = {label for _, label in calls}
        for kind, label in calls:
            content_labels.add(label)
            validation.check(label in labels, f"Chapter 2 component uses unknown label: {label}")
            if label not in labels:
                continue
            item = labels[label]
            validation.check(item.get("type") == kind, f"{label}: component type {kind} != registry type {item.get('type')}")
            if kind == "exercise":
                exercise_counter += 1
                expected_number = f"{section_number}.{chr(64 + exercise_counter)}"
            else:
                theorem_counter += 1
                expected_number = f"{section_number}.{theorem_counter}"
            validation.check(item.get("number") == expected_number, f"{label}: expected number {expected_number}, found {item.get('number')}")
        registered = {
            label for label, item in labels.items()
            if item.get("path") == web_path and item.get("type") in NUMBERED_TYPES
        }
        validation.check(used == registered, f"{section_number} registry/component mismatch: registry-only={sorted(registered-used)}, content-only={sorted(used-registered)}")

    markdown = "\n".join(
        (ROOT / "content" / "vector-spaces" / slug / "index.md").read_text(encoding="utf-8")
        for slug in slugs.values()
    )
    expected_diagrams = len(re.findall(r"\\begin\{tikzcd\}", source)) + len(re.findall(r"\\begin\{figure\}", source))
    actual_diagrams = len(re.findall(r"<book\.diagram\b", markdown))
    actual_index = len(re.findall(r"<book\.index\b", markdown))
    validation.check(actual_diagrams == expected_diagrams, f"Chapter 2 diagram count: expected {expected_diagrams}, found {actual_diagrams}")
    validation.check(actual_index == len(re.findall(r"\\index\{", source)), "Chapter 2 index occurrence count does not match source")
    validation.check(len(re.findall(r"footnote-reference", markdown)) == len(re.findall(r"\\footnote\{", source)), "Chapter 2 footnote count does not match source")

    source_aliases = set(re.findall(r"\\label\{([^}]+)\}", source)) - {"cha:VS"}
    for old in source_aliases:
        validation.check(old in aliases, f"Chapter 2 source label is not registered as an alias: {old}")
    for reference in re.findall(r'<book\.ref\s+label="([^"]+)"', markdown):
        canonical = aliases.get(reference, reference)
        validation.check(canonical in labels, f"unresolved Chapter 2 web reference: {reference}")

    validation.note(
        "Chapter 2 structure: "
        + ", ".join(f"{kind}={totals[kind]}" for kind in types if totals[kind])
        + f", proof={totals['proof']}, diagram={actual_diagrams}, index={actual_index}"
    )


def validate_multilinear_structure(
    validation: Validation,
    labels: dict[str, dict[str, object]],
    aliases: dict[str, str],
) -> None:
    source = (ROOT / "latex" / "03Multi.tex").read_text(encoding="utf-8")
    section_matches = list(re.finditer(r"\\section\{([^}]+)\}(?:\s*\\label\{[^}]+\})?", source))
    slugs = {
        "Bilinear maps and tensor products": "bilinear-maps-and-tensor-products",
        "Symmetric and exterior algebras": "symmetric-and-exterior-algebras",
        "The determinant": "the-determinant",
        "Computing the inverse matrix": "computing-the-inverse-matrix",
    }
    totals = Counter()
    markdown_parts = []
    for index, match in enumerate(section_matches, 1):
        title = match.group(1)
        end = section_matches[index].start() if index < len(section_matches) else len(source)
        section_source = source[match.end() : end]
        slug = slugs[title]
        markdown = (ROOT / "content" / "multilinear-algebra" / slug / "index.md").read_text(encoding="utf-8")
        markdown_parts.append(markdown)
        number = f"3.{index}"
        path = f"/multilinear-algebra/{slug}/"
        for kind in sorted(NUMBERED_TYPES):
            expected = len(re.findall(rf"\\begin\{{{kind}\}}", section_source))
            actual = len(re.findall(rf"<book\.{re.escape(kind)}\b", markdown))
            validation.check(actual == expected, f"{number} {kind} count: expected {expected}, found {actual}")
            totals[kind] += actual
        expected_proofs = len(re.findall(r"\\begin\{proof\}", section_source))
        actual_proofs = len(re.findall(r"<book\.proof\b", markdown))
        validation.check(actual_proofs == expected_proofs, f"{number} proof count: expected {expected_proofs}, found {actual_proofs}")
        totals["proof"] += actual_proofs

        theorem_counter = exercise_counter = 0
        calls = component_calls(markdown, NUMBERED_TYPES)
        used = {label for _, label in calls}
        for kind, label in calls:
            validation.check(label in labels, f"Chapter 3 component uses unknown label: {label}")
            if label not in labels:
                continue
            validation.check(labels[label].get("type") == kind, f"{label}: registry/component type mismatch")
            if kind == "exercise":
                exercise_counter += 1
                expected_number = f"{number}.{chr(64 + exercise_counter)}"
            else:
                theorem_counter += 1
                expected_number = f"{number}.{theorem_counter}"
            validation.check(labels[label].get("number") == expected_number, f"{label}: expected number {expected_number}, found {labels[label].get('number')}")
        registered = {label for label, item in labels.items() if item.get("path") == path and item.get("type") in NUMBERED_TYPES}
        validation.check(used == registered, f"{number} registry/component mismatch: registry-only={sorted(registered-used)}, content-only={sorted(used-registered)}")

    markdown = "\n".join(markdown_parts)
    diagrams = len(re.findall(r"<book\.diagram\b", markdown))
    index_count = len(re.findall(r"<book\.index\b", markdown))
    validation.check(diagrams == len(re.findall(r"\\begin\{tikzcd\}|\\begin\{figure\}", source)), "Chapter 3 diagram count does not match source")
    validation.check(index_count == len(re.findall(r"\\index\{", source)), "Chapter 3 index count does not match source")
    for old in set(re.findall(r"\\label\{([^}]+)\}", source)) - {"cha:Multi"}:
        validation.check(old in aliases, f"Chapter 3 source label is not registered as an alias: {old}")
    for reference in re.findall(r'<book\.ref\s+label="([^"]+)"', markdown):
        validation.check(aliases.get(reference, reference) in labels, f"unresolved Chapter 3 web reference: {reference}")
    validation.note(
        "Chapter 3 structure: "
        + ", ".join(f"{kind}={totals[kind]}" for kind in sorted(NUMBERED_TYPES) if totals[kind])
        + f", proof={totals['proof']}, diagram={diagrams}, index={index_count}"
    )


def validate_modules_structure(validation: Validation, labels: dict[str, dict[str, object]], aliases: dict[str, str]) -> None:
    source = (ROOT / "latex" / "04Module.tex").read_text(encoding="utf-8")
    markdown = "\n".join(path.read_text(encoding="utf-8") for path in (ROOT / "content" / "linear-algebra-without-division").rglob("index.md"))
    totals = {}
    for kind in sorted(NUMBERED_TYPES):
        expected = len(re.findall(rf"\\begin\{{{kind}\}}", source))
        actual = len(re.findall(rf"<book\.{kind}\b", markdown))
        validation.check(actual == expected, f"Chapter 4 {kind} count: expected {expected}, found {actual}")
        totals[kind] = actual
    proofs = len(re.findall(r"<book\.proof\b", markdown))
    diagrams = len(re.findall(r"<book\.diagram\b", markdown))
    indexes = len(re.findall(r"<book\.index\b", markdown))
    validation.check(proofs == len(re.findall(r"\\begin\{proof\}", source)), "Chapter 4 proof count does not match source")
    validation.check(diagrams == len(re.findall(r"\\begin\{tikzcd\}|\\begin\{figure\}", source)), "Chapter 4 diagram count does not match source")
    validation.check(indexes == len(re.findall(r"\\index\{", source)), "Chapter 4 index count does not match source")
    for old in set(re.findall(r"\\label\{([^}]+)\}", source)) - {"cha:Module"}:
        validation.check(old in aliases, f"Chapter 4 source label is not registered as an alias: {old}")
    validation.note("Chapter 4 structure: " + ", ".join(f"{k}={v}" for k,v in totals.items() if v) + f", proof={proofs}, diagram={diagrams}, index={indexes}")


def validate_hilbert_and_backmatter(
    validation: Validation,
    labels: dict[str, dict[str, object]],
    aliases: dict[str, str],
) -> None:
    source = (ROOT / "latex" / "05LinRC.tex").read_text(encoding="utf-8")
    validation.check("Duality in linear programming" not in source, "empty linear-programming section remains in release LaTeX")
    matches = list(re.finditer(r"\\section\{([^}]+)\}(?:\s*\\label\{[^}]+\})?", source))
    slugs = [
        "a-bit-of-analysis", "inner-products", "operators-on-hilbert-spaces",
        "the-spectral-theorem", "positivity-of-operators",
    ]
    validation.check(not (ROOT / "content" / "linear-algebra-over-r-and-c" / "duality-in-linear-programming").exists(), "empty linear-programming section was published")
    totals = Counter()
    chapter_markdown = []
    for index, (match, slug) in enumerate(zip(matches, slugs), 1):
        end = matches[index].start() if index < len(matches) else len(source)
        section_source = source[match.end():end]
        path = f"/linear-algebra-over-r-and-c/{slug}/"
        markdown = (ROOT / "content" / "linear-algebra-over-r-and-c" / slug / "index.md").read_text(encoding="utf-8")
        chapter_markdown.append(markdown)
        number = f"5.{index}"
        for kind in sorted(NUMBERED_TYPES):
            expected = len(re.findall(rf"\\begin\{{{kind}\}}", section_source))
            actual = len(re.findall(rf"<book\.{kind}\b", markdown))
            validation.check(actual == expected, f"{number} {kind} count: expected {expected}, found {actual}")
            totals[kind] += actual
        theorem_counter = exercise_counter = 0
        calls = component_calls(markdown, NUMBERED_TYPES)
        used = {label for _, label in calls}
        for kind, label in calls:
            validation.check(label in labels, f"Chapter 5 component uses unknown label: {label}")
            if label not in labels:
                continue
            if kind == "exercise":
                exercise_counter += 1
                expected_number = f"{number}.{chr(64 + exercise_counter)}"
            else:
                theorem_counter += 1
                expected_number = f"{number}.{theorem_counter}"
            validation.check(labels[label].get("number") == expected_number, f"{label}: expected {expected_number}, found {labels[label].get('number')}")
        registered = {label for label,item in labels.items() if item.get("path") == path and item.get("type") in NUMBERED_TYPES}
        validation.check(used == registered, f"{number} registry/component mismatch: registry-only={sorted(registered-used)}, content-only={sorted(used-registered)}")
    markdown = "\n".join(chapter_markdown)
    proofs = len(re.findall(r"<book\.proof\b", markdown)); diagrams = len(re.findall(r"<book\.diagram\b", markdown)); indexes = len(re.findall(r"<book\.index\b", markdown))
    validation.check(proofs == len(re.findall(r"\\begin\{proof\}", source)), "Chapter 5 proof count does not match source")
    validation.check(diagrams == len(re.findall(r"\\begin\{tikzcd\}", source)), "Chapter 5 diagram count does not match source")
    validation.check(indexes == len(re.findall(r"\\index\{", source)), "Chapter 5 index count does not match source")
    for old in set(re.findall(r"\\label\{([^}]+)\}", source)) - {"cha:LinRC"}:
        validation.check(old in aliases, f"Chapter 5 source label is not registered: {old}")
    validation.note("Chapter 5 structure: " + ", ".join(f"{k}={totals[k]}" for k in sorted(NUMBERED_TYPES) if totals[k]) + f", proof={proofs}, diagram={diagrams}, index={indexes}")

    ep_source = (ROOT / "latex" / "06Epilo.tex").read_text(encoding="utf-8")
    ep = (ROOT / "content" / "epilogue" / "index.md").read_text(encoding="utf-8")
    theorem_counter = exercise_counter = 0
    for kind, label in component_calls(ep, NUMBERED_TYPES):
        if kind == "exercise":
            exercise_counter += 1; expected = f"E.{chr(64+exercise_counter)}"
        else:
            theorem_counter += 1; expected = f"E.{theorem_counter}"
        validation.check(label in labels and labels[label].get("number") == expected, f"{label}: expected Epilogue number {expected}")
    for kind in sorted(NUMBERED_TYPES):
        validation.check(len(re.findall(rf"<book\.{kind}\b", ep)) == len(re.findall(rf"\\begin\{{{kind}\}}", ep_source)), f"Epilogue {kind} count does not match source")
    validation.check(len(re.findall(r"<book\.index\b", ep)) == len(re.findall(r"\\index\{", ep_source)), "Epilogue index count does not match source")
    validation.check(len(re.findall(r"<book\.diagram\b", ep)) == len(re.findall(r"\\begin\{figure\}", ep_source)), "Epilogue figure count does not match source")
    validation.note(f"Epilogue structure: definition={len(re.findall(r'<book\.definition\b', ep))}, theorem={len(re.findall(r'<book\.theorem\b', ep))}, diagram=1, index={len(re.findall(r'<book\.index\b', ep))}")

    pre_source = (ROOT / "latex" / "00Preface.tex").read_text(encoding="utf-8")
    preface = (ROOT / "content" / "preface" / "index.md").read_text(encoding="utf-8")
    validation.check(len(re.findall(r"^## ", preface, re.MULTILINE)) == len(re.findall(r"\\subsection\*\{", pre_source)), "Preface subsection count does not match source")
    validation.check("Here, I keep a list of chores" not in pre_source and r"\sectionline" not in pre_source, "private working list remains in release Preface LaTeX")
    validation.check("Here, I keep a list of chores" not in preface and not re.search(r"<book\.list_item\b", preface), "private Preface working list was published")
    validation.check(len(re.findall(r'<book\.ref\s+label="', preface)) == len(re.findall(r"\\ref\{", pre_source)), "Preface reference count does not match source")
    validation.note("Preface structure: 3 subsections, 5 chapter references; private working list excluded")

    all_markdown = "\n".join(path.read_text(encoding="utf-8") for path in (ROOT / "content").rglob("*.md"))
    for reference in re.findall(r'<book\.ref\s+label="([^"]+)"', all_markdown):
        validation.check(aliases.get(reference, reference) in labels, f"unresolved web reference: {reference}")
    all_source = "\n".join(path.read_text(encoding="utf-8") for path in sorted((ROOT / "latex").glob("0*.tex")))
    for source_label in set(re.findall(r"\\label\{([^}]+)\}", all_source)):
        validation.check(source_label in aliases, f"source label is not registered as an alias: {source_label}")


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


def validate_release_artifacts(validation: Validation) -> None:
    validation.check(DOWNLOAD_PDF.is_file(), "latest downloadable PDF is missing")
    validation.check(not (ROOT / "latex" / "LinAlg.pdf").exists(), "a second PDF copy exists under latex/")
    validation.check(not (ROOT / "static" / "downloads" / "LinAlg-2020.pdf").exists(), "dated PDF artifact still exists")
    if DOWNLOAD_PDF.is_file():
        validation.note("PDF: one rolling-release download")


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

    local_hosts = {"", "127.0.0.1", "localhost"}
    for source, document in parsed.items():
        for href in document.links:
            parsed_url = urlparse(href)
            if parsed_url.scheme not in {"", "http", "https"} or (parsed_url.hostname or "") not in local_hosts:
                continue
            target = source if not parsed_url.path else public_target(parsed_url.path)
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

    validate_source_graph(validation)
    validate_pilot_structure(validation, labels, aliases)
    validate_sets_structure(validation, labels, aliases)
    validate_vector_spaces_structure(validation, labels, aliases)
    validate_multilinear_structure(validation, labels, aliases)
    validate_modules_structure(validation, labels, aliases)
    validate_hilbert_and_backmatter(validation, labels, aliases)
    validate_math_source(validation)
    validate_index(validation)
    validate_diagrams(validation)
    validate_release_artifacts(validation)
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
