#!/usr/bin/env python3
"""Compile checked-in TikZ snippets to SVG assets.

Requires `tectonic` and `pdftocairo`. Generated SVGs are committed so this
script is not part of a normal Zola build.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIR = ROOT / "diagrams" / "src"
OUTPUT_DIR = ROOT / "static" / "diagrams"

PREAMBLE = r"""\documentclass{article}
\usepackage[active,tightpage]{preview}
\setlength\PreviewBorder{5pt}
\usepackage{amsmath}
\usepackage{amssymb}
\usepackage{tikz-cd}
\DeclareMathOperator{\id}{id}
\DeclareMathOperator{\im}{im}
\DeclareMathOperator{\coker}{coker}
\DeclareMathOperator{\Hom}{Hom}
\DeclareMathOperator{\Mor}{Mor}
\DeclareMathOperator{\vspan}{span}
\DeclareMathOperator{\rank}{rank}
\DeclareMathOperator{\tr}{tr}
\DeclareMathOperator{\Sym}{Sym}
\newcommand{\extp}{\bigwedge}
\begin{document}
\begin{preview}
"""
POSTAMBLE = "\\end{preview}\n\\end{document}\n"


def require_tool(name: str) -> None:
    if shutil.which(name) is None:
        raise SystemExit(f"required tool not found: {name}")


def render(source: Path) -> Path:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    destination = OUTPUT_DIR / f"{source.stem}.svg"
    with tempfile.TemporaryDirectory(prefix="linalg-diagram-") as temporary:
        work = Path(temporary)
        tex = work / "diagram.tex"
        tex.write_text(PREAMBLE + source.read_text(encoding="utf-8") + POSTAMBLE, encoding="utf-8")
        subprocess.run(
            ["tectonic", "--keep-logs", tex.name],
            cwd=work,
            check=True,
            stdout=subprocess.DEVNULL,
        )
        subprocess.run(
            ["pdftocairo", "-svg", "diagram.pdf", str(destination)],
            cwd=work,
            check=True,
        )
    return destination


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("names", nargs="*", help="diagram stems; defaults to every source")
    args = parser.parse_args()

    require_tool("tectonic")
    require_tool("pdftocairo")
    sources = sorted(SOURCE_DIR.glob("*.tex"))
    if args.names:
        wanted = set(args.names)
        sources = [source for source in sources if source.stem in wanted]
        missing = wanted - {source.stem for source in sources}
        if missing:
            raise SystemExit(f"unknown diagram source(s): {', '.join(sorted(missing))}")

    for source in sources:
        output = render(source)
        print(f"rendered {output.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
