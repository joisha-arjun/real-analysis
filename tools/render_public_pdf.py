#!/usr/bin/env python3
"""Build the downloadable PDF from the release LaTeX source."""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIR = ROOT / "latex"
OUTPUT = ROOT / "static" / "downloads" / "RealAnalysis.pdf"
INDEX_ENTRY = re.compile(r"\\indexentry\{(.*)\|hyperpage\}\{([^}]*)\}")


def index_part(value: str) -> tuple[str, str]:
    sort_key, separator, display = value.partition("@")
    return sort_key.casefold(), display if separator else sort_key


def build_index(index_file: Path, output_file: Path) -> None:
    entries: dict[str, dict[str | None, set[int]]] = {}
    displays: dict[tuple[str, str | None], str] = {}
    for line in index_file.read_text(encoding="utf-8").splitlines():
        match = INDEX_ENTRY.fullmatch(line)
        if not match:
            raise RuntimeError(f"unsupported index entry: {line}")
        term, page_text = match.groups()
        parent_text, separator, child_text = term.partition("!")
        parent_sort, parent_display = index_part(parent_text)
        child_sort = child_display = None
        if separator:
            child_sort, child_display = index_part(child_text)
        entries.setdefault(parent_sort, {}).setdefault(child_sort, set()).add(int(page_text))
        displays[(parent_sort, None)] = parent_display
        if child_sort is not None:
            displays[(parent_sort, child_sort)] = child_display or child_sort

    lines = [r"\begin{theindex}"]
    previous_letter = ""
    for parent in sorted(entries):
        letter = parent[:1].upper()
        if previous_letter and letter != previous_letter:
            lines.append(r"\indexspace")
        previous_letter = letter
        children = entries[parent]
        pages = children.get(None, set())
        suffix = ", " + ", ".join(rf"\hyperpage{{{page}}}" for page in sorted(pages)) if pages else ""
        lines.append(rf"\item {displays[(parent, None)]}{suffix}")
        for child in sorted(item for item in children if item is not None):
            child_pages = ", ".join(rf"\hyperpage{{{page}}}" for page in sorted(children[child]))
            lines.append(rf"  \subitem {displays[(parent, child)]}, {child_pages}")
    lines.extend((r"\end{theindex}", ""))
    output_file.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    if shutil.which("tectonic") is None:
        raise SystemExit("Tectonic is required to rebuild the public PDF")

    with tempfile.TemporaryDirectory(prefix="linalg-public-pdf-") as temporary:
        work = Path(temporary)
        for source in SOURCE_DIR.glob("*.tex"):
            shutil.copy2(source, work / source.name)

        subprocess.run(
            ["tectonic", "--keep-intermediates", "RealAnalysis.tex"],
            cwd=work,
            check=True,
        )
        build_index(work / "RealAnalysis.idx", work / "RealAnalysis.ind")
        subprocess.run(
            ["tectonic", "--keep-intermediates", "--reruns", "1", "RealAnalysis.tex"],
            cwd=work,
            check=True,
        )
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(work / "RealAnalysis.pdf", OUTPUT)

    print(f"wrote {OUTPUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
