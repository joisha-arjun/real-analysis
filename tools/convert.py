#!/usr/bin/env python3
"""Convert the controlled LaTeX manuscript into reviewable Zola Markdown.

This is intentionally a source-specific converter rather than a general TeX
parser. Semantic IDs and diagram descriptions remain curated data; the parser
handles the manuscript's known environments and preserves TeX mathematics for
MathJax. Run without --write to preview generated files under a temporary
output directory.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import string
import tempfile
import textwrap
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SEMANTIC_TYPES = {
    "definition",
    "example",
    "exercise",
    "proposition",
    "theorem",
    "lemma",
    "corollary",
    "remark",
}

SETS_LABELS = {
    "Sets and maps": [
        "sets.set", "sets.natural-number-examples", "sets.subset", "sets.difference",
        "sets.subset-transitive", "sets.equality-by-inclusion", "sets.intersection-union",
        "sets.difference-partition", "sets.intersection-union-associative", "sets.distributive",
        "sets.cartesian-product", "sets.map", "sets.parabola-map", "sets.empty-singleton-maps",
        "sets.identity", "sets.composition", "sets.identity-composition",
        "sets.composition-associative", "sets.image", "sets.image-laws", "sets.bijection",
        "sets.surjection-image", "sets.composition-properties", "sets.composite-properties",
        "sets.bijection-inverse", "sets.finite",
    ],
    "Products, coproducts, and sets of maps": [
        "sets.product-associative", "sets.product", "sets.empty-product",
        "sets.product-empty-factor", "sets.choice", "sets.projection-surjective",
        "sets.coproduct", "sets.coproduct-cardinality", "sets.empty-coproduct",
        "sets.coproduct-injection", "sets.map-set", "sets.map-set-cardinality", "sets.currying",
    ],
    "Fun with diagrams": [
        "sets.product-universal", "sets.coproduct-universal", "sets.fiber-product",
    ],
    "Equivalence classes": [
        "sets.equivalence-relation", "sets.equivalence-class", "sets.classes-partition",
        "sets.quotient", "sets.quotient-universal", "sets.generated-equivalence",
        "sets.generated-equivalence-example", "sets.generated-equivalence-valid",
        "sets.generated-equivalence-minimal", "sets.generated-quotient-universal",
        "sets.pushout", "sets.integers-as-quotient", "sets.rationals-as-quotient",
    ],
}

SETS_SECTIONS = {
    "Sets and maps": ("sets.maps", "sets-and-maps", "1.1"),
    "Products, coproducts, and sets of maps": (
        "sets.constructions", "products-coproducts-and-sets-of-maps", "1.2"
    ),
    "Fun with diagrams": ("sets.diagrams", "fun-with-diagrams", "1.3"),
    "Equivalence classes": ("sets.equivalence", "equivalence-classes", "1.4"),
}

SETS_DIAGRAMS = {
    "Fun with diagrams": [
        "sets-commutative-square",
        "sets-commutative-grid",
        "sets-product-universal",
        "sets-product-comparison",
        "sets-product-inverses",
        "sets-coproduct-universal",
        "sets-fiber-product",
    ],
    "Equivalence classes": [
        "sets-quotient-universal",
        "sets-generated-quotient-universal",
        "sets-pushout",
    ],
}

VS_SECTIONS = {
    "Fields": ("vs.fields", "fields", "2.1"),
    "Vector spaces": ("vs.spaces", "vector-spaces", "2.2"),
    "Matrices": ("vs.matrices", "matrices", "2.3"),
    "Products and direct sums": ("vs.products", "products-and-direct-sums", "2.4"),
    "Subspaces and quotients": ("vs.quotients", "subspaces-and-quotients", "2.5"),
    "Vector spaces from linear maps": ("vs.maps", "vector-spaces-from-linear-maps", "2.6"),
    "Bases and dimension": ("vs.bases", "bases-and-dimension", "2.7"),
    "Dual spaces": ("vs.duals", "dual-spaces", "2.8"),
    "Linear algebra in combinatorics": ("vs.combinatorics", "linear-algebra-in-combinatorics", "2.9"),
}

# These labels are deliberately curated rather than inferred from wording.
# Their order follows numbered environments in the manuscript.
VS_LABELS = {
    "Fields": [
        "vs.field", "vs.number-fields", "vs.finite-field", "vs.field-cancellation",
        "vs.multiplication-by-zero", "vs.gaussian-rationals", "vs.characteristic",
        "vs.characteristic-prime", "vs.characteristic-zero-rationals",
    ],
    "Vector spaces": [
        "vs.vector-space", "vs.coordinate-space-three", "vs.coordinate-space-n",
        "vs.zero-space", "vs.field-as-space", "vs.reals-over-rationals",
        "vs.continuous-functions", "vs.inverse-axiom-redundant", "vs.linear-map",
        "vs.identity-zero-linear", "vs.zero-preservation", "vs.linear-composition",
        "vs.zero-space-maps", "vs.cauchy-equation", "vs.isomorphism",
        "vs.isomorphism-composition", "vs.isomorphism-bijection",
    ],
    "Matrices": [
        "vs.matrix", "vs.maps-from-field", "vs.column-vector-remark",
        "vs.identity-matrix", "vs.matrix-composition",
    ],
    "Products and direct sums": [
        "vs.function-space", "vs.function-space-vector", "vs.pullback-linear",
        "vs.free-space", "vs.free-space-vector", "vs.free-space-universal",
        "vs.pullback-not-finite", "vs.free-map-functorial", "vs.binary-product",
        "vs.binary-product-vector", "vs.product", "vs.function-space-as-product",
        "vs.product-universal", "vs.product-proof-details", "vs.direct-sum",
        "vs.direct-sum-vector", "vs.free-space-as-direct-sum",
        "vs.direct-sum-universal", "vs.direct-sum-proof-details",
        "vs.free-space-coproduct", "vs.product-matrix", "vs.direct-sum-matrix",
    ],
    "Subspaces and quotients": [
        "vs.subspace-criterion", "vs.subspace", "vs.injection-as-subspace",
        "vs.subspace-sum-intersection", "vs.internal-direct-sum",
        "vs.subspace-distributivity-fails", "vs.quotient-relation",
        "vs.quotient-space", "vs.surjection-as-quotient", "vs.quotient-universal",
        "vs.trivial-quotient", "vs.second-isomorphism", "vs.third-isomorphism",
    ],
    "Vector spaces from linear maps": [
        "vs.kernel-image", "vs.kernel-image-subspaces", "vs.image-factorization",
        "vs.injective-kernel", "vs.first-isomorphism", "vs.kernel-universal",
        "vs.cokernel", "vs.cokernel-universal", "vs.kernel-cokernel-image",
        "vs.exact-sequence", "vs.zero-composite", "vs.exact-injective-surjective",
        "vs.short-exact-quotient", "vs.exact-matrix-condition", "vs.canonical-short-exact",
        "vs.canonical-exact", "vs.four-five-lemma", "vs.hom-space",
        "vs.hom-from-field", "vs.hom-to-product", "vs.hom-from-direct-sum",
        "vs.covariant-hom-left-exact", "vs.contravariant-hom-left-exact",
    ],
    "Bases and dimension": [
        "vs.independence-spanning-basis", "vs.independence-criterion",
        "vs.spanning-criterion", "vs.span", "vs.basis-criterion", "vs.basis-existence",
        "vs.free-classification", "vs.adjoin-independent-vector", "vs.zorn-lemma",
        "vs.maps-from-basis", "vs.extend-independent-set", "vs.basis-between-sets",
        "vs.free-map-properties", "vs.short-exact-splits", "vs.sections-example",
        "vs.split-short-exact", "vs.injection-surjection-duality", "vs.compare-free-spaces",
        "vs.basis-exchange", "vs.compare-bases", "vs.basis-cardinality",
        "vs.finite-basis-equivalence", "vs.dimension", "vs.coordinate-space-dimension",
        "vs.dimension-map-comparison", "vs.direct-sum-dimension", "vs.quotient-dimension",
        "vs.exact-dimension-sum", "vs.equal-dimension-maps", "vs.one-sided-matrix-inverse",
        "vs.rank", "vs.kernel-image-computation", "vs.five-point-conic",
        "vs.polynomial-interpolation", "vs.ordered-basis", "vs.matrix-vector-coordinates",
        "vs.matrix-composition-coordinates", "vs.change-of-basis", "vs.change-basis-computation",
    ],
    "Dual spaces": [
        "vs.dual", "vs.coordinate-dual", "vs.free-space-dual", "vs.dual-dimension",
        "vs.dual-basis-evaluation", "vs.dual-basis-choice", "vs.dual-direct-sum",
        "vs.dual-injection-surjection", "vs.dual-exact", "vs.contravariant-hom-exact",
        "vs.covariant-hom-exact", "vs.functionals-separate-points",
        "vs.functionals-detect-span", "vs.linear-equation-contradiction", "vs.dual-rank",
        "vs.transpose", "vs.row-column-rank", "vs.double-dual-injective",
        "vs.double-dual-finite", "vs.double-dual-natural", "vs.dual-hom-isomorphism",
        "vs.annihilator", "vs.functional-system-criterion",
    ],
    "Linear algebra in combinatorics": [
        "vs.too-many-vectors", "vs.underdetermined-system", "vs.oddtown",
        "vs.eventown", "vs.odd-intersections", "vs.equal-unions", "vs.graham-pollak",
        "vs.fisher-inequality", "vs.rectangle-squares", "vs.midpoint-rationals",
        "vs.iran-distances", "vs.polynomial-functions-finite-field", "vs.dvir-kakeya",
        "vs.german-tst-coloring", "vs.usamo-dining", "vs.putnam-icosahedron",
    ],
}

VS_DIAGRAMS = {
    "Products and direct sums": [
        "vs-free-space-universal", "vs-free-map", "vs-product-universal",
        "vs-binary-product", "vs-direct-sum-universal", "vs-binary-direct-sum",
        "vs-free-space-coproduct",
    ],
    "Subspaces and quotients": ["vs-quotient-universal"],
    "Vector spaces from linear maps": [
        "vs-kernel-universal", "vs-cokernel-universal", "vs-map-square",
        "vs-kernel-cokernel-map", "vs-exact-three", "vs-exact-long",
        "vs-exact-matrix", "vs-four-lemma", "vs-five-lemma",
    ],
    "Bases and dimension": ["vs-short-exact", "vs-coordinate-composition"],
    "Dual spaces": ["vs-dual-identification", "vs-double-dual-natural"],
}

VS_FIGURES = {
    "Subspaces and quotients": [("vs-quotient-visual", "vs.quotient-visual", "2.1")],
    "Bases and dimension": [("vs-sections-visual", "vs.sections-visual", "2.2")],
    "Dual spaces": [("vs-dual-visual", "vs.dual-visual", "2.3")],
}

MULTI_SECTIONS = {
    "Bilinear maps and tensor products": ("multi.tensor", "bilinear-maps-and-tensor-products", "3.1"),
    "Symmetric and exterior algebras": ("multi.algebras", "symmetric-and-exterior-algebras", "3.2"),
    "The determinant": ("multi.determinant", "the-determinant", "3.3"),
    "Computing the inverse matrix": ("multi.inverse", "computing-the-inverse-matrix", "3.4"),
}

MULTI_LABELS = {
    "Bilinear maps and tensor products": [
        "multi.bilinear", "multi.bilinear-space", "multi.bilinear-hom",
        "multi.evaluation-bilinear", "multi.coordinate-bilinear", "multi.tensor-product",
        "multi.tensor-existence", "multi.tensor-hom", "multi.scalar-tensor",
        "multi.coordinate-tensor-dimension", "multi.tensor-basis", "multi.tensor-dimension",
        "multi.tensor-map-composition", "multi.tensor-symmetry", "multi.tensor-associativity",
        "multi.tensor-direct-sum", "multi.tensor-exact", "multi.tensor-dual-hom",
        "multi.dual-tensor-hom", "multi.tensor-dual-finite-rank", "multi.trace",
        "multi.matrix-trace", "multi.trace-basis-independent", "multi.trace-linearity",
        "multi.trace-cyclic", "multi.trace-tensor", "multi.trace-commutator",
    ],
    "Symmetric and exterior algebras": [
        "multi.multilinear", "multi.tensor-classifies-multilinear", "multi.symmetric-map",
        "multi.functional-symmetric", "multi.permutation-signature", "multi.transpositions",
        "multi.signature-parity", "multi.alternating-map", "multi.alternating-swap",
        "multi.symmetric-power", "multi.symmetric-power-existence", "multi.symmetric-power-basis",
        "multi.symmetric-power-dimension", "multi.symmetric-algebra", "multi.symmetric-functorial",
        "multi.symmetric-not-exact", "multi.exterior-power", "multi.exterior-power-existence",
        "multi.exterior-power-basis", "multi.exterior-power-dimension", "multi.cross-product",
        "multi.exterior-algebra", "multi.graded-commutativity", "multi.odd-square-zero",
        "multi.wedge-independence", "multi.exterior-functorial", "multi.direct-sum-powers",
        "multi.exterior-dual",
    ],
    "The determinant": [
        "multi.determinant", "multi.determinant-invertibility", "multi.permutation-determinant",
        "multi.dual-determinant", "multi.determinant-computation", "multi.determinant-formula",
        "multi.determinant-polynomial", "multi.determinant-formula-variant",
        "multi.determinant-multiplicative-direct", "multi.determinant-short-exact",
        "multi.characteristic-coefficients", "multi.pfaffian", "multi.block-determinant",
        "multi.sylvester-identity", "multi.sylvester-block-identity",
    ],
    "Computing the inverse matrix": [
        "multi.coordinate-subspace", "multi.minor", "multi.minor-ordering",
        "multi.rank-by-minors", "multi.cramers-rule", "multi.adjugate",
        "multi.laplace-expansion", "multi.row-operations", "multi.elementary-matrices",
        "multi.row-operation-matrices", "multi.elementary-determinants",
        "multi.elementary-inverses", "multi.row-echelon", "multi.row-rank-preserved",
        "multi.reduced-row-echelon", "multi.inverse-elimination", "multi.augmented-systems",
    ],
}

MULTI_DIAGRAMS = {
    "Bilinear maps and tensor products": [
        "multi-tensor-universal", "multi-tensor-map", "multi-tensor-composition",
    ],
    "Symmetric and exterior algebras": [
        "multi-multilinear-universal", "multi-symmetric-universal", "multi-exterior-universal",
    ],
    "The determinant": ["multi-determinant-short-exact"],
}

HILBERT_SECTIONS = {
    "A bit of analysis": ("hilbert.analysis", "a-bit-of-analysis", "5.1"),
    "Inner products": ("hilbert.inner-products", "inner-products", "5.2"),
    "Operators on Hilbert spaces": ("hilbert.operators", "operators-on-hilbert-spaces", "5.3"),
    "The spectral theorem": ("hilbert.spectral", "the-spectral-theorem", "5.4"),
    "Positivity of operators": ("hilbert.positivity", "positivity-of-operators", "5.5"),
}

TOPOLOGY_SECTIONS = {
    "Metric Spaces": (
        "basic-topology.metric-spaces",
        "metric-spaces",
        "2.1",
    ),
    "Compact Sets": (
        "basic-topology.compact-sets",
        "compact-sets",
        "2.2",
    ),
    "Perfect Sets": (
        "basic-topology.perfect-sets",
        "perfect-sets",
        "2.3",
    ),
    "Connected Sets": (
        "basic-topology.connected-sets",
        "connected-sets",
        "2.4",
    ),
    "Exercises": (
        "basic-topology.exercises",
        "exercises",
        "2.5",
    ),
}

MODULE_SECTIONS = {
    "Commutative rings": ("modules.rings", "commutative-rings", "4.1"),
    "Modules": ("modules.modules", "modules", "4.2"),
    "Classification of finitely generated modules over a PID": ("modules.pid", "classification-over-a-pid", "4.3"),
    "Frobenius and Jordan normal form": ("modules.normal-forms", "frobenius-and-jordan-normal-form", "4.4"),
    "Eigenvalues and eigenvectors": ("modules.eigenvalues", "eigenvalues-and-eigenvectors", "4.5"),
}

MULTI_FIGURES = {
    "Symmetric and exterior algebras": [("multi-wedge-visual", "multi.wedge-visual", "3.1")],
    "The determinant": [("multi-determinant-volume", "multi.determinant-volume", "3.2")],
    "Computing the inverse matrix": [
        ("multi-row-echelon-algorithm", "multi.row-echelon-algorithm", "3.3"),
        ("multi-gaussian-elimination", "multi.gaussian-elimination", "3.4"),
    ],
}


@dataclass
class ConversionState:
    section_title: str
    section_number: str
    path: str
    labels: list[str]
    diagrams: list[str]
    namespace: str = "sets"
    label_index: int = 0
    diagram_index: int = 0
    theorem_counter: int = 0
    exercise_counter: int = 0
    index_counts: Counter[str] = field(default_factory=Counter)
    label_records: list[dict[str, object]] = field(default_factory=list)
    index_records: list[dict[str, str]] = field(default_factory=list)
    diagram_sources: dict[str, str] = field(default_factory=dict)
    footnotes: list[tuple[str, str]] = field(default_factory=list)

    def next_label(self, kind: str, title: str, aliases: list[str]) -> tuple[str, str]:
        if self.label_index >= len(self.labels):
            raise ValueError(f"{self.section_title}: missing semantic label for {kind}")
        label = self.labels[self.label_index]
        self.label_index += 1
        if kind == "exercise":
            self.exercise_counter += 1
            number = f"{self.section_number}.{chr(64 + self.exercise_counter)}"
        else:
            self.theorem_counter += 1
            number = f"{self.section_number}.{self.theorem_counter}"
        self.label_records.append({
            "label": label,
            "type": kind,
            "number": number,
            "title": title,
            "path": self.path,
            "anchor": label.split(".", 1)[1],
            "available": True,
            "aliases": aliases,
        })
        return label, number

    def next_diagram(self, source: str) -> str:
        if self.diagram_index >= len(self.diagrams):
            raise ValueError(f"{self.section_title}: missing diagram ID")
        identifier = self.diagrams[self.diagram_index]
        self.diagram_index += 1
        self.diagram_sources[identifier] = source.strip() + "\n"
        return identifier

    def index_anchor(self, term: str, context: str) -> str:
        base = slugify(re.sub(r"!", "-", term))
        self.index_counts[base] += 1
        suffix = f"-{self.index_counts[base]}" if self.index_counts[base] > 1 else ""
        anchor = f"idx-{self.namespace}-{base}{suffix}"
        self.index_records.append({
            "term": term,
            "anchor": anchor,
            "context": context,
            "path": self.path,
        })
        return anchor


def slugify(value: str) -> str:
    value = re.sub(r"\\[A-Za-z]+", "", value)
    value = re.sub(r"[^A-Za-z0-9]+", "-", value).strip("-").lower()
    return value or "entry"


def infer_semantic_labels(text: str, prefix: str) -> list[str]:
    """Infer stable candidate IDs; the resulting registry remains reviewable data."""
    pattern = re.compile(r"\\begin\{(" + "|".join(sorted(SEMANTIC_TYPES)) + r")\}(?:\[([^]]*)\])?")
    labels, counts, used = [], Counter(), set()
    for match in pattern.finditer(text):
        kind, title = match.group(1), match.group(2) or ""
        body_end, _ = find_matching_end(text, match.end(), kind)
        body = text[match.end():body_end]
        alias = re.search(r"\\label\{([^}]+)\}", body)
        slogan = re.search(r"\\slogan\{([^}]+)\}", body)
        term = re.search(r"\\textdef\{([^}]+)\}|\\index\{([^}]+)\}", body)
        seed = alias.group(1).split(":", 1)[-1].split(".")[-1] if alias else title
        if not seed and slogan:
            seed = " ".join(slogan.group(1).split()[:7])
        if not seed and term:
            seed = term.group(1) or term.group(2)
        counts[kind] += 1
        base = "-".join(slugify(seed).split("-")[:5]) if seed else f"{kind}-{counts[kind]}"
        candidate = f"{prefix}.{base}"
        suffix = 2
        while candidate in used:
            candidate = f"{prefix}.{base}-{suffix}"
            suffix += 1
        used.add(candidate)
        labels.append(candidate)
    return labels


def find_matching_end(text: str, start: int, environment: str) -> tuple[int, int]:
    token = re.compile(rf"\\(begin|end)\{{{re.escape(environment)}\}}")
    depth = 1
    for match in token.finditer(text, start):
        depth += 1 if match.group(1) == "begin" else -1
        if depth == 0:
            return match.start(), match.end()
    raise ValueError(f"unclosed {environment} environment")


def replace_diagrams(text: str, state: ConversionState) -> str:
    display = re.compile(r"\\\[(.*?)\\\]", re.DOTALL)

    def display_replacement(match: re.Match[str]) -> str:
        body = match.group(1)
        if r"\begin{tikzcd}" not in body:
            return match.group(0)
        identifier = state.next_diagram(body)
        return f'\n\n{{{{ <book.diagram id="{identifier}" /> }}}}\n\n'

    return display.sub(display_replacement, text)


def parse_braced(text: str, start: int) -> tuple[str, int]:
    """Return the contents and end offset for a balanced braced argument."""
    if start >= len(text) or text[start] != "{":
        raise ValueError("expected braced TeX argument")
    depth = 1
    index = start + 1
    while index < len(text):
        if text[index] == "{" and (index == 0 or text[index - 1] != "\\"):
            depth += 1
        elif text[index] == "}" and (index == 0 or text[index - 1] != "\\"):
            depth -= 1
            if depth == 0:
                return text[start + 1 : index], index + 1
        index += 1
    raise ValueError("unclosed braced TeX argument")


def replace_footnotes(text: str, state: ConversionState) -> str:
    token = r"\footnote"
    position = 0
    while (start := text.find(token, position)) >= 0:
        argument_start = start + len(token)
        body, end = parse_braced(text, argument_start)
        number = len(state.footnotes) + 1
        slug = state.section_number.replace(".", "-")
        identifier = f"fn-{state.namespace}-{slug}-{number}"
        state.footnotes.append((identifier, body.strip()))
        reference = (
            f'<sup class="footnote-reference"><a id="{identifier}-ref" '
            f'href="#{identifier}" aria-label="Footnote {number}">{number}</a></sup>'
        )
        text = text[:start] + reference + text[end:]
        position = start + len(reference)
    return text


def replace_index_commands(text: str, state: ConversionState, context: str) -> str:
    token = r"\index"
    position = 0
    while (start := text.find(token, position)) >= 0:
        term, end = parse_braced(text, start + len(token))
        anchor = state.index_anchor(term, context)
        replacement = f'{{{{ <book.index anchor="{anchor}" /> }}}}'
        text = text[:start] + replacement + text[end:]
        position = start + len(replacement)
    return text


def replace_links(text: str) -> str:
    token = r"\href"
    position = 0
    while (start := text.find(token, position)) >= 0:
        url, middle = parse_braced(text, start + len(token))
        label, end = parse_braced(text, middle)
        replacement = f"[{label}]({url})"
        text = text[:start] + replacement + text[end:]
        position = start + len(replacement)
    return text


def replace_custom_lists(text: str, state: ConversionState, context: str) -> str:
    pattern = re.compile(r"\\begin\{(itemize|enumerate)\}(.*?)\\end\{\1\}", re.DOTALL)

    def replacement(match: re.Match[str]) -> str:
        body = match.group(2)
        items = list(re.finditer(r"\\item(?:\[([^]]+)\])?\s*", body))
        if not items:
            return match.group(0)
        custom = any(item.group(1) for item in items)
        rendered = ["{% <book.labeled_list> %}"] if custom else []
        for index, item in enumerate(items):
            end = items[index + 1].start() if index + 1 < len(items) else len(body)
            item_body = body[item.end() : end].strip()
            if custom:
                marker = item.group(1) or "•"
                rendered.extend((f'{{% <book.labeled_item marker="{marker}"> %}}', item_body, "{% </book.labeled_item> %}"))
            else:
                rendered.extend(("{% <book.list_item> %}", item_body, "{% </book.list_item> %}"))
        if custom:
            rendered.append("{% </book.labeled_list> %}")
        else:
            rendered = ["{% <book.bullet_list> %}"] + rendered + ["{% </book.bullet_list> %}"]
        return "\n\n" + "\n".join(rendered) + "\n\n"

    while pattern.search(text):
        text = pattern.sub(replacement, text)
    return text


def protect_math(body: str) -> str:
    # Named delimiters avoid Markdown/MathJax ambiguity around escaped braces.
    # Delimit control words explicitly so `\{a\}` cannot become the
    # undefined MathJax command `\lbracea` (and likewise for `\rbrace`).
    body = body.replace(r"\{", r"\lbrace ").replace(r"\}", r"\rbrace ")
    body = body.replace("_", "&#95;")
    output: list[str] = []
    index = 0
    punctuation = set(string.punctuation)
    while index < len(body):
        if body[index] != "\\":
            output.append(body[index])
            index += 1
            continue
        end = index
        while end < len(body) and body[end] == "\\":
            end += 1
        count = end - index
        following = body[end] if end < len(body) else ""
        output.append("\\" * (count * 2 if count >= 2 or following in punctuation else count))
        index = end
    return "".join(output)


def transform_outside_math(text: str, state: ConversionState, context: str) -> str:
    text = re.sub(r"\\label\{[^}]+\}", "", text)
    text = replace_links(text)

    def textdef(match: re.Match[str]) -> str:
        return f"<dfn>{match.group(1)}</dfn>"

    text = re.sub(r"\\textdef\{([^{}]+)\}", textdef, text)
    text = re.sub(r"\\emph\{([^{}]+)\}", r"*\1*", text)
    text = re.sub(r"\\textbf\{([^{}]+)\}", r"**\1**", text)
    text = re.sub(r"\\texttt\{([^{}]+)\}", r"`\1`", text)
    text = re.sub(r"\\textit\{([^{}]+)\}", r"*\1*", text)
    text = re.sub(r"\\text\{([^{}]+)\}", r"\1", text)
    text = re.sub(r"\\subsection\*\{([^{}]+)\}", r"\n\n## \1\n\n", text)

    def index_entry(match: re.Match[str]) -> str:
        anchor = state.index_anchor(match.group(1), context)
        return f'{{{{ <book.index anchor="{anchor}" /> }}}}'

    text = re.sub(r"\\index\{([^{}]+)\}", index_entry, text)
    text = re.sub(
        r"\\ref\{([^}]+)\}",
        lambda match: f'{{{{ <book.ref label="{match.group(1).replace("--", "DOUBLEHYPHENPLACEHOLDER")}" /> }}}}',
        text,
    )
    text = re.sub(
        r"\\slogan\{([^{}]+)\}",
        lambda match: f'\n\n{{{{ <book.slogan text="{match.group(1)}" /> }}}}\n\n',
        text,
    )
    text = text.replace(r"\sectionline", '\n\n{{ <book.break /> }}\n\n')
    text = text.replace(r"\bigskip", "").replace(r"\medskip", "").replace(r"\noindent", "")
    text = text.replace(r"\begin{flushright}", '<div class="signature">').replace(r"\end{flushright}", "</div>")
    text = text.replace("``", "“").replace("''", "”")
    text = text.replace(r'\"{\i}', "ï")
    for source, replacement in ((r'\"{o}', "ö"), (r'\"{O}', "Ö"), (r'\"{a}', "ä"), (r'\"{u}', "ü")):
        text = text.replace(source, replacement)
    text = text.replace("---", "—").replace("--", "–")
    text = text.replace("~", " ")
    text = text.replace("DOUBLEHYPHENPLACEHOLDER", "--")
    return text


def process_math(text: str, state: ConversionState, context: str) -> str:
    output: list[str] = []
    index = 0
    while index < len(text):
        if text.startswith("$$", index):
            delimiter = "$$"
        elif text[index] == "$":
            delimiter = "$"
        else:
            next_math = text.find("$", index)
            end = len(text) if next_math < 0 else next_math
            output.append(transform_outside_math(text[index:end], state, context))
            index = end
            continue
        end = text.find(delimiter, index + len(delimiter))
        if end < 0:
            raise ValueError(f"unclosed math delimiter in {state.section_title}")
        output.append(delimiter)
        output.append(protect_math(text[index + len(delimiter) : end]))
        output.append(delimiter)
        index = end + len(delimiter)
    return "".join(output)


def sentence_lines(text: str) -> str:
    lines: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            if lines and lines[-1] != "":
                lines.append("")
            continue
        if line.startswith(("{%", "{{", "$$", "1. ", "<")) or line.endswith(("%}", "}}", "$$")):
            lines.append(line)
            continue
        chunks: list[str] = []
        start = 0
        in_math = False
        index = 0
        while index < len(line) - 1:
            if line[index] == "$":
                in_math = not in_math
            if not in_math and line[index] in ".!?" and line[index + 1].isspace():
                prefix = line[max(0, index - 4) : index + 1].lower()
                rest = line[index + 1 :].lstrip()
                if rest and (rest[0].isupper() or rest[0] in "([") and not prefix.endswith(("i.e.", "e.g.")):
                    chunks.append(line[start : index + 1].strip())
                    start = len(line) - len(rest)
                    index = start
                    continue
            index += 1
        chunks.append(line[start:].strip())
        lines.extend(chunk for chunk in chunks if chunk)
    while lines and lines[-1] == "":
        lines.pop()
    return "\n".join(lines)


def convert_plain(text: str, state: ConversionState, context: str) -> str:
    text = replace_footnotes(text, state)
    text = replace_index_commands(text, state, context)
    text = replace_custom_lists(text, state, context)
    # Definition terms can contain inline math, so convert them before splitting
    # the text into mathematical and non-mathematical segments.
    text = re.sub(r"\\textdef\{([^{}]+)\}", r"<dfn>\1</dfn>", text)
    text = re.sub(
        r"\\begin\{align\*\}(.*?)\\end\{align\*\}",
        lambda match: "\n\n$$\n\\begin{aligned}" + match.group(1) + "\\end{aligned}\n$$\n\n",
        text,
        flags=re.DOTALL,
    )
    text = re.sub(
        r"\\\[(.*?)\\\]",
        lambda match: "\n\n$$\n" + match.group(1).strip() + "\n$$\n\n",
        text,
        flags=re.DOTALL,
    )
    text = process_math(text, state, context)
    return sentence_lines(text)


def attribute_text(text: str) -> str:
    return (
        text.replace("---", "—").replace("--", "–")
        .replace("``", "“").replace("''", "”").replace("\\", "\\\\").replace('"', "&quot;")
    )


def convert_fragment(text: str, state: ConversionState, context: str) -> str:
    environments = SEMANTIC_TYPES | {"proof", "custom"}
    environment = re.compile(r"\\begin\{(" + "|".join(sorted(environments)) + r")\}(?:\[([^]]*)\])?")
    output: list[str] = []
    position = 0
    while match := environment.search(text, position):
        output.append(convert_plain(text[position : match.start()], state, context))
        kind, title = match.group(1), match.group(2) or ""
        body_end, token_end = find_matching_end(text, match.end(), kind)
        body = text[match.end() : body_end]
        if kind == "proof":
            proof_title = title or "Proof"
            proof_label = ""
            title_reference = re.fullmatch(r"(.+?)~?\\ref\{([^}]+)\}", proof_title)
            if title_reference:
                proof_title, proof_label = title_reference.groups()
            converted_body = convert_fragment(body, state, proof_title)
            arguments = [f'title="{attribute_text(proof_title)}"']
            if proof_label:
                arguments.append(f'label="{proof_label}"')
            output.append(
                f"\n\n{{% <book.proof {' '.join(arguments)}> %}}\n"
                f"{converted_body.strip()}\n{{% </book.proof> %}}\n\n"
            )
        elif kind == "custom":
            custom_title = title or "Note"
            custom_label = ""
            title_reference = re.fullmatch(r"(.+?)~?\\ref\{([^}]+)\}", custom_title)
            if title_reference:
                custom_title, custom_label = title_reference.groups()
            custom_title = attribute_text(custom_title)
            converted_body = convert_fragment(body, state, custom_title)
            component = "goal" if custom_title == "Goal" else "custom"
            arguments = [f'title="{custom_title}"']
            if custom_label:
                arguments.append(f'label="{custom_label}"')
            output.append(
                f"\n\n{{% <book.{component} {' '.join(arguments)}> %}}\n"
                f"{converted_body.strip()}\n{{% </book.{component}> %}}\n\n"
            )
        else:
            aliases = re.findall(r"\\label\{([^}]+)\}", body)
            slogan_match = re.search(r"\\slogan\{([^{}]+)\}", body)
            slogan = slogan_match.group(1) if slogan_match else ""
            body = re.sub(r"\\slogan\{[^{}]+\}", "", body)
            label, number = state.next_label(kind, title, aliases)
            converted_body = convert_fragment(body, state, f"{kind.capitalize()} {number}")
            arguments = [f'label="{label}"']
            if title:
                arguments.append(f'title="{attribute_text(title)}"')
            if slogan:
                arguments.append(f'slogan="{attribute_text(slogan)}"')
            output.append(
                f"\n\n{{% <book.{kind} {' '.join(arguments)}> %}}\n"
                f"{converted_body.strip()}\n"
                f"{{% </book.{kind}> %}}\n\n"
            )
        position = token_end
    output.append(convert_plain(text[position:], state, context))
    return re.sub(r"\n{3,}", "\n\n", "".join(output)).strip() + "\n"


def render_footnotes(state: ConversionState) -> str:
    if not state.footnotes:
        return ""
    items = ["\n{% <book.footnotes> %}"]
    # Copy first: converting a note must not affect the list being iterated.
    for number, (identifier, raw) in enumerate(list(state.footnotes), 1):
        converted = convert_plain(raw, state, f"Footnote {number}").strip().replace("\n", " ")
        items.append(
            f'{number}. <span id="{identifier}">{converted}</span> '
            f'<a class="footnote-backref" href="#{identifier}-ref" aria-label="Back to reference">↩</a>'
        )
    items.append("{% </book.footnotes> %}\n")
    return "\n".join(items)


def extract_figure(text: str, state: ConversionState) -> tuple[str, dict[str, object] | None]:
    pattern = re.compile(r"\\begin\{figure\}.*?\\end\{figure\}", re.DOTALL)
    match = pattern.search(text)
    if not match:
        return text, None
    figure = match.group(0)
    picture = re.search(r"(\\begin\{tikzpicture\}.*?\\end\{tikzpicture\})", figure, re.DOTALL)
    caption = re.search(r"\\caption\{([^}]+)\}", figure)
    legacy = re.search(r"\\label\{([^}]+)\}", figure)
    if not picture or not caption:
        raise ValueError("unsupported figure structure")
    identifier = "sets-equivalence-visual"
    state.diagram_sources[identifier] = picture.group(1).strip() + "\n"
    record = {
        "id": identifier,
        "label": "sets.equivalence-visual",
        "type": "figure",
        "number": "1.1",
        "caption": caption.group(1),
        "aliases": [legacy.group(1)] if legacy else [],
    }
    replacement = f'\n\n{{{{ <book.diagram id="{identifier}" /> }}}}\n\n'
    return text[: match.start()] + replacement + text[match.end() :], record


def extract_figures(
    text: str,
    state: ConversionState,
    figures: list[tuple[str, str, str]],
) -> tuple[str, list[dict[str, object]]]:
    records: list[dict[str, object]] = []
    pattern = re.compile(r"\\begin\{figure\}(?:\[[^]]*\])?.*?\\end\{figure\}", re.DOTALL)
    figure_index = 0
    while match := pattern.search(text):
        if figure_index >= len(figures):
            raise ValueError(f"{state.section_title}: missing figure metadata")
        identifier, label, number = figures[figure_index]
        figure_index += 1
        figure = match.group(0)
        picture = re.search(r"(\\begin\{tikzpicture\}.*?\\end\{tikzpicture\})", figure, re.DOTALL)
        caption_match = re.search(r"\\caption\{", figure)
        legacy = re.search(r"\\label\{([^}]+)\}", figure)
        if not picture or not caption_match:
            raise ValueError(f"{state.section_title}: unsupported figure structure")
        caption, _ = parse_braced(figure, caption_match.end() - 1)
        state.diagram_sources[identifier] = picture.group(1).strip() + "\n"
        record = {
            "id": identifier,
            "label": label,
            "type": "figure",
            "number": number,
            "title": caption,
            "caption": caption,
            "path": state.path,
            "anchor": label.split(".", 1)[1],
            "available": True,
            "aliases": [legacy.group(1)] if legacy else [],
        }
        records.append(record)
        replacement = f'\n\n{{{{ <book.diagram id="{identifier}" /> }}}}\n\n'
        text = text[: match.start()] + replacement + text[match.end() :]
    if figure_index != len(figures):
        raise ValueError(f"{state.section_title}: {len(figures)-figure_index} unused figures")
    return text, records


def split_source(source: str) -> tuple[str, list[tuple[str, str]]]:
    chapter_start = source.find(r"\chapter")
    if chapter_start < 0:
        raise ValueError("chapter heading not found")
    position = chapter_start + len(r"\chapter")
    if position < len(source) and source[position] == "[":
        position = source.index("]", position) + 1
    while position < len(source) and source[position].isspace():
        position += 1
    _, position = parse_braced(source, position)
    label = re.match(r"\s*\\label\{[^}]+\}", source[position:])
    chapter_end = position + (label.end() if label else 0)
    sections = list(re.finditer(r"\\section\{([^}]+)\}(?:\s*\\label\{[^}]+\})?", source))
    intro = source[chapter_end : sections[0].start()]
    output = []
    for index, section in enumerate(sections):
        end = sections[index + 1].start() if index + 1 < len(sections) else len(source)
        output.append((section.group(1), source[section.end() : end]))
    return intro, output


def convert_sets(output_root: Path) -> dict[str, object]:
    source = (ROOT / "latex" / "01Sets.tex").read_text(encoding="utf-8")
    intro, sections = split_source(source)
    all_labels: list[dict[str, object]] = []
    all_index: list[dict[str, str]] = []
    all_diagrams: dict[str, str] = {}
    figure_record = None
    chapter_index_counts: Counter[str] = Counter()

    chapter_state = ConversionState("Sets", "1", "/sets/", [], [], index_counts=chapter_index_counts)
    chapter_body = convert_plain(intro, chapter_state, "Chapter 1")
    chapter_dir = output_root / "content" / "sets"
    chapter_dir.mkdir(parents=True, exist_ok=True)
    (chapter_dir / "_index.md").write_text(
        "+++\ntitle = \"Sets\"\ntemplate = \"chapter.html\"\npage_template = \"page.html\"\n"
        "sort_by = \"weight\"\nweight = 10\n[extra]\nbook_id = \"sets\"\nnumber = 1\n+++\n\n"
        + chapter_body,
        encoding="utf-8",
    )

    for weight, (title, body) in enumerate(sections, 1):
        section_id, slug, number = SETS_SECTIONS[title]
        state = ConversionState(
            title,
            number,
            f"/sets/{slug}/",
            SETS_LABELS[title],
            SETS_DIAGRAMS.get(title, []),
            index_counts=chapter_index_counts,
        )
        if title == "Equivalence classes":
            body, figure_record = extract_figure(body, state)
        body = replace_diagrams(body, state)
        converted = convert_fragment(body, state, f"§{number} {title}")
        if state.label_index != len(state.labels):
            raise ValueError(f"{title}: {len(state.labels)-state.label_index} unused labels")
        if state.diagram_index != len(state.diagrams):
            raise ValueError(f"{title}: {len(state.diagrams)-state.diagram_index} unused diagrams")
        page_dir = chapter_dir / slug
        page_dir.mkdir(parents=True, exist_ok=True)
        (page_dir / "index.md").write_text(
            f'+++\ntitle = "{title}"\ntemplate = "page.html"\nweight = {weight * 10}\n'
            f'[extra]\nbook_id = "{section_id}"\nnumber = "{number}"\n'
            f'source = "latex/01Sets.tex"\n+++\n\n{converted}',
            encoding="utf-8",
        )
        all_labels.extend(state.label_records)
        all_index.extend(state.index_records)
        all_diagrams.update(state.diagram_sources)

    diagram_dir = output_root / "diagrams" / "src"
    diagram_dir.mkdir(parents=True, exist_ok=True)
    for identifier, diagram_source in all_diagrams.items():
        (diagram_dir / f"{identifier}.tex").write_text(diagram_source, encoding="utf-8")

    return {
        "labels": all_labels,
        "index": all_index,
        "diagrams": sorted(all_diagrams),
        "figure": figure_record,
    }


def convert_vector_spaces(output_root: Path) -> dict[str, object]:
    source = (ROOT / "latex" / "02VecSp.tex").read_text(encoding="utf-8")
    intro, sections = split_source(source)
    all_labels: list[dict[str, object]] = []
    all_index: list[dict[str, str]] = []
    all_diagrams: dict[str, str] = {}
    all_figures: list[dict[str, object]] = []
    chapter_index_counts: Counter[str] = Counter()

    chapter_state = ConversionState(
        "Vector spaces", "2", "/vector-spaces/", [], [], namespace="vs",
        index_counts=chapter_index_counts,
    )
    chapter_body = convert_plain(intro, chapter_state, "Chapter 2")
    chapter_dir = output_root / "content" / "vector-spaces"
    chapter_dir.mkdir(parents=True, exist_ok=True)
    (chapter_dir / "_index.md").write_text(
        "+++\ntitle = \"Vector spaces\"\ntemplate = \"chapter.html\"\n"
        "page_template = \"page.html\"\nsort_by = \"weight\"\nweight = 20\n"
        "[extra]\nbook_id = \"vs\"\nnumber = 2\n+++\n\n"
        + chapter_body + render_footnotes(chapter_state),
        encoding="utf-8",
    )
    all_index.extend(chapter_state.index_records)

    for weight, (title, body) in enumerate(sections, 1):
        section_id, slug, number = VS_SECTIONS[title]
        state = ConversionState(
            title,
            number,
            f"/vector-spaces/{slug}/",
            VS_LABELS[title],
            VS_DIAGRAMS.get(title, []),
            namespace="vs",
            index_counts=chapter_index_counts,
        )
        body, figure_records = extract_figures(body, state, VS_FIGURES.get(title, []))
        body = replace_diagrams(body, state)
        converted = convert_fragment(body, state, f"§{number} {title}")
        converted += render_footnotes(state)
        if state.label_index != len(state.labels):
            raise ValueError(f"{title}: {len(state.labels)-state.label_index} unused labels")
        if state.diagram_index != len(state.diagrams):
            raise ValueError(f"{title}: {len(state.diagrams)-state.diagram_index} unused diagrams")
        page_dir = chapter_dir / slug
        page_dir.mkdir(parents=True, exist_ok=True)
        (page_dir / "index.md").write_text(
            f'+++\ntitle = "{title}"\ntemplate = "page.html"\nweight = {weight * 10}\n'
            f'[extra]\nbook_id = "{section_id}"\nnumber = "{number}"\n'
            f'source = "latex/02VecSp.tex"\n+++\n\n{converted}',
            encoding="utf-8",
        )
        all_labels.extend(state.label_records)
        all_index.extend(state.index_records)
        all_diagrams.update(state.diagram_sources)
        all_figures.extend(figure_records)

    diagram_dir = output_root / "diagrams" / "src"
    diagram_dir.mkdir(parents=True, exist_ok=True)
    for identifier, diagram_source in all_diagrams.items():
        (diagram_dir / f"{identifier}.tex").write_text(diagram_source, encoding="utf-8")

    section_records = []
    section_aliases = {
        "vs.spaces": ["sec:2.VS"],
        "vs.products": ["sec:2.prodcoprod"],
        "vs.quotients": ["sec:2.subquot"],
        "vs.maps": ["sec:2.kercoker"],
    }
    for title, (section_id, slug, number) in VS_SECTIONS.items():
        section_records.append({
            "label": section_id,
            "type": "section",
            "number": number,
            "title": title,
            "path": f"/vector-spaces/{slug}/",
            "anchor": "top",
            "available": True,
            "aliases": section_aliases.get(section_id, []),
        })

    return {
        "labels": all_labels,
        "index": all_index,
        "diagrams": sorted(all_diagrams),
        "figures": all_figures,
        "sections": section_records,
    }


def convert_multilinear(output_root: Path) -> dict[str, object]:
    source = (ROOT / "latex" / "03Multi.tex").read_text(encoding="utf-8")
    intro, sections = split_source(source)
    all_labels: list[dict[str, object]] = []
    all_index: list[dict[str, str]] = []
    all_diagrams: dict[str, str] = {}
    all_figures: list[dict[str, object]] = []
    chapter_index_counts: Counter[str] = Counter()

    chapter_state = ConversionState(
        "Multilinear algebra", "3", "/multilinear-algebra/", [], [], namespace="multi",
        index_counts=chapter_index_counts,
    )
    chapter_body = convert_plain(intro, chapter_state, "Chapter 3")
    chapter_dir = output_root / "content" / "multilinear-algebra"
    chapter_dir.mkdir(parents=True, exist_ok=True)
    (chapter_dir / "_index.md").write_text(
        "+++\ntitle = \"Multilinear algebra\"\ntemplate = \"chapter.html\"\n"
        "page_template = \"page.html\"\nsort_by = \"weight\"\nweight = 30\n"
        "[extra]\nbook_id = \"multi\"\nnumber = 3\n+++\n\n"
        + chapter_body + render_footnotes(chapter_state), encoding="utf-8",
    )

    for weight, (title, body) in enumerate(sections, 1):
        section_id, slug, number = MULTI_SECTIONS[title]
        state = ConversionState(
            title, number, f"/multilinear-algebra/{slug}/", MULTI_LABELS[title],
            MULTI_DIAGRAMS.get(title, []), namespace="multi", index_counts=chapter_index_counts,
        )
        body, figures = extract_figures(body, state, MULTI_FIGURES.get(title, []))
        body = replace_diagrams(body, state)
        converted = convert_fragment(body, state, f"§{number} {title}") + render_footnotes(state)
        if state.label_index != len(state.labels):
            raise ValueError(f"{title}: {len(state.labels)-state.label_index} unused labels")
        if state.diagram_index != len(state.diagrams):
            raise ValueError(f"{title}: {len(state.diagrams)-state.diagram_index} unused diagrams")
        page_dir = chapter_dir / slug
        page_dir.mkdir(parents=True, exist_ok=True)
        (page_dir / "index.md").write_text(
            f'+++\ntitle = "{title}"\ntemplate = "page.html"\nweight = {weight * 10}\n'
            f'[extra]\nbook_id = "{section_id}"\nnumber = "{number}"\n'
            f'source = "latex/03Multi.tex"\n+++\n\n{converted}', encoding="utf-8",
        )
        all_labels.extend(state.label_records)
        all_index.extend(state.index_records)
        all_diagrams.update(state.diagram_sources)
        all_figures.extend(figures)

    diagram_dir = output_root / "diagrams" / "src"
    diagram_dir.mkdir(parents=True, exist_ok=True)
    for identifier, diagram_source in all_diagrams.items():
        (diagram_dir / f"{identifier}.tex").write_text(diagram_source, encoding="utf-8")

    section_records = [
        {
            "label": section_id, "type": "section", "number": number, "title": title,
            "path": f"/multilinear-algebra/{slug}/", "anchor": "top",
            "available": True, "aliases": ["sec:3.4"] if section_id == "multi.inverse" else [],
        }
        for title, (section_id, slug, number) in MULTI_SECTIONS.items()
    ]
    return {
        "labels": all_labels, "index": all_index, "diagrams": sorted(all_diagrams),
        "figures": all_figures, "sections": section_records,
    }


def convert_modules(output_root: Path) -> dict[str, object]:
    source = (ROOT / "latex" / "04Module.tex").read_text(encoding="utf-8")
    intro, sections = split_source(source)
    labels, indexes, diagrams, figures = [], [], {}, []
    counts: Counter[str] = Counter()
    chapter_dir = output_root / "content" / "linear-algebra-without-division"
    chapter_dir.mkdir(parents=True, exist_ok=True)
    chapter_state = ConversionState("Linear algebra without division", "4", "/linear-algebra-without-division/", [], [], namespace="modules", index_counts=counts)
    (chapter_dir / "_index.md").write_text(
        "+++\ntitle = \"Linear algebra without division\"\ntemplate = \"chapter.html\"\npage_template = \"page.html\"\nsort_by = \"weight\"\nweight = 40\n[extra]\nbook_id = \"modules\"\nnumber = 4\n+++\n\n"
        + convert_plain(intro, chapter_state, "Chapter 4"), encoding="utf-8")
    for weight, (title, body) in enumerate(sections, 1):
        section_id, slug, number = MODULE_SECTIONS[title]
        state = ConversionState(title, number, f"/linear-algebra-without-division/{slug}/", infer_semantic_labels(body, section_id), ["modules-quotient-universal"] if section_id == "modules.modules" else [], namespace="modules", index_counts=counts)
        figure_meta = [("modules-free-submodule", "modules.free-submodule", "4.1")] if section_id == "modules.pid" else []
        body, found_figures = extract_figures(body, state, figure_meta)
        body = replace_diagrams(body, state)
        converted = convert_fragment(body, state, f"§{number} {title}") + render_footnotes(state)
        if state.label_index != len(state.labels) or state.diagram_index != len(state.diagrams):
            raise ValueError(f"{title}: conversion metadata mismatch")
        page_dir = chapter_dir / slug; page_dir.mkdir(parents=True, exist_ok=True)
        (page_dir / "index.md").write_text(f'+++\ntitle = "{title}"\ntemplate = "page.html"\nweight = {weight*10}\n[extra]\nbook_id = "{section_id}"\nnumber = "{number}"\nsource = "latex/04Module.tex"\n+++\n\n{converted}', encoding="utf-8")
        labels += state.label_records; indexes += state.index_records; diagrams.update(state.diagram_sources); figures += found_figures
    diagram_dir = output_root / "diagrams" / "src"; diagram_dir.mkdir(parents=True, exist_ok=True)
    for identifier, source_text in diagrams.items(): (diagram_dir / f"{identifier}.tex").write_text(source_text, encoding="utf-8")
    section_aliases = {"modules.normal-forms": ["sec:4.4"], "modules.eigenvalues": ["sec:4.5"]}
    section_records = [{"label": i, "type":"section", "number":n, "title":t, "path":f"/linear-algebra-without-division/{s}/", "anchor":"top", "available":True, "aliases":section_aliases.get(i, [])} for t,(i,s,n) in MODULE_SECTIONS.items()]
    return {"labels":labels,"index":indexes,"diagrams":sorted(diagrams),"figures":figures,"sections":section_records}


def convert_hilbert(output_root: Path) -> dict[str, object]:
    source = (ROOT / "latex" / "05LinRC.tex").read_text(encoding="utf-8")
    source = re.sub(r"^\s*%.*$", "", source, flags=re.MULTILINE)
    intro, sections = split_source(source)
    labels, indexes, diagrams = [], [], {}
    counts: Counter[str] = Counter()
    chapter_dir = output_root / "content" / "linear-algebra-over-r-and-c"
    chapter_dir.mkdir(parents=True, exist_ok=True)
    chapter_state = ConversionState("Linear algebra over R and C", "5", "/linear-algebra-over-r-and-c/", [], [], namespace="hilbert", index_counts=counts)
    (chapter_dir / "_index.md").write_text(
        "+++\ntitle = \"Linear algebra over R and C\"\ntemplate = \"chapter.html\"\npage_template = \"page.html\"\nsort_by = \"weight\"\nweight = 50\n[extra]\nbook_id = \"hilbert\"\nnumber = 5\n+++\n\n" + convert_plain(intro, chapter_state, "Chapter 5"), encoding="utf-8")
    diagram_ids = {"Positivity of operators": ["hilbert-image-isometry", "hilbert-singular-factorization", "hilbert-singular-extension"]}
    for weight, (title, body) in enumerate(sections, 1):
        section_id, slug, number = HILBERT_SECTIONS[title]
        state = ConversionState(title, number, f"/linear-algebra-over-r-and-c/{slug}/", infer_semantic_labels(body, section_id), diagram_ids.get(title, []), namespace="hilbert", index_counts=counts)
        body = replace_diagrams(body, state)
        converted = convert_fragment(body, state, f"§{number} {title}") + render_footnotes(state)
        if state.label_index != len(state.labels) or state.diagram_index != len(state.diagrams): raise ValueError(f"{title}: conversion metadata mismatch")
        page_dir = chapter_dir / slug; page_dir.mkdir(parents=True, exist_ok=True)
        (page_dir / "index.md").write_text(f'+++\ntitle = "{title}"\ntemplate = "page.html"\nweight = {weight*10}\n[extra]\nbook_id = "{section_id}"\nnumber = "{number}"\nsource = "latex/05LinRC.tex"\n+++\n\n{converted}', encoding="utf-8")
        labels += state.label_records; indexes += state.index_records; diagrams.update(state.diagram_sources)
    diagram_dir = output_root / "diagrams" / "src"; diagram_dir.mkdir(parents=True, exist_ok=True)
    for identifier, source_text in diagrams.items(): (diagram_dir / f"{identifier}.tex").write_text(source_text, encoding="utf-8")
    sections_data = [{"label":i,"type":"section","number":n,"title":t,"path":f"/linear-algebra-over-r-and-c/{s}/","anchor":"top","available":True,"aliases":[]} for t,(i,s,n) in HILBERT_SECTIONS.items()]
    return {"labels":labels,"index":indexes,"diagrams":sorted(diagrams),"figures":[],"sections":sections_data}

def convert_topology(output_root: Path) -> dict[str, object]:
    source = (ROOT / "latex" / "02Topology.tex").read_text(encoding="utf-8")
    source = re.sub(r"^\s*%.*$", "", source, flags=re.MULTILINE)
    intro, sections = split_source(source)
    labels, indexes, diagrams = [], [], {}
    counts: Counter[str] = Counter()
    chapter_dir = output_root / "content" / "basic-topology"
    chapter_dir.mkdir(parents=True, exist_ok=True)
    chapter_state = ConversionState("Basic Topology", "2", "/basic-topology/", [], [], namespace="basic-topology", index_counts=counts)
    (chapter_dir / "_index.md").write_text(
        "+++\ntitle = \"Basic Topology\"\ntemplate = \"chapter.html\"\npage_template = \"page.html\"\nsort_by = \"weight\"\nweight = 20\n[extra]\nbook_id = \"basic-topology\"\nnumber = 2\n+++\n\n" + convert_plain(intro, chapter_state, "Chapter 2"), encoding="utf-8")
    diagram_ids = {}
    for weight, (title, body) in enumerate(sections, 1):
        section_id, slug, number = TOPOLOGY_SECTIONS[title]
        state = ConversionState(title, number, f"/basic-topology/{slug}/", infer_semantic_labels(body, section_id), diagram_ids.get(title, []), namespace="basic-topology", index_counts=counts)
        body = replace_diagrams(body, state)
        converted = convert_fragment(body, state, f"§{number} {title}") + render_footnotes(state)
        if state.label_index != len(state.labels) or state.diagram_index != len(state.diagrams): raise ValueError(f"{title}: conversion metadata mismatch")
        page_dir = chapter_dir / slug; page_dir.mkdir(parents=True, exist_ok=True)
        (page_dir / "index.md").write_text(f'+++\ntitle = "{title}"\ntemplate = "page.html"\nweight = {weight*10}\n[extra]\nbook_id = "{section_id}"\nnumber = "{number}"\nsource = "latex/02Topology.tex"\n+++\n\n{converted}', encoding="utf-8")
        labels += state.label_records; indexes += state.index_records; diagrams.update(state.diagram_sources)
    diagram_dir = output_root / "diagrams" / "src"; diagram_dir.mkdir(parents=True, exist_ok=True)
    for identifier, source_text in diagrams.items(): (diagram_dir / f"{identifier}.tex").write_text(source_text, encoding="utf-8")
    sections_data = [{"label":i,"type":"section","number":n,"title":t,"path":f"/basic-topology/{s}/","anchor":"top","available": t in {title for title, _ in sections},"aliases":[]} for t,(i,s,n) in TOPOLOGY_SECTIONS.items()]
    return {"labels":labels,"index":indexes,"diagrams":sorted(diagrams),"figures":[],"sections":sections_data}



def strip_unnumbered_chapter(source: str) -> str:
    source = re.sub(r"\\chapter\*\{[^}]+\}\s*\\addcontentsline\{[^}]+\}\{[^}]+\}\{[^}]+\}", "", source, count=1)
    return source


def convert_preface(output_root: Path) -> dict[str, object]:
    source = strip_unnumbered_chapter((ROOT / "latex" / "00Preface.tex").read_text(encoding="utf-8"))
    state = ConversionState("Preface", "P", "/preface/", [], [], namespace="preface")
    body = convert_plain(source, state, "Preface")
    page = output_root / "content" / "preface"; page.mkdir(parents=True, exist_ok=True)
    (page / "index.md").write_text('+++\ntitle = "Preface"\ntemplate = "frontmatter.html"\nweight = 1\n[extra]\nbook_id = "preface"\nsource = "latex/00Preface.tex"\n+++\n\n' + body, encoding="utf-8")
    return {"labels":[],"index":state.index_records,"diagrams":[],"figures":[],"sections":[]}


def convert_epilogue(output_root: Path) -> dict[str, object]:
    source = strip_unnumbered_chapter((ROOT / "latex" / "06Epilo.tex").read_text(encoding="utf-8"))
    source = source.replace(r"Exercise~\ref{exer:2.8.contravariant_hom_exact}", "Exercise 2.8.F").replace(r"Similar to Exercise~\ref{exer:2.6.homcontexact}", "Similar to Exercise 2.6.S")
    state = ConversionState("Epilogue", "E", "/epilogue/", infer_semantic_labels(source, "epilogue"), [], namespace="epilogue")
    source, figures = extract_figures(source, state, [("epilogue-manifolds", "epilogue.manifolds-visual", "E.1")])
    converted = convert_fragment(source, state, "Epilogue") + render_footnotes(state)
    page = output_root / "content" / "epilogue"; page.mkdir(parents=True, exist_ok=True)
    (page / "index.md").write_text('+++\ntitle = "Epilogue"\ntemplate = "backmatter.html"\nweight = 1000\n[extra]\nbook_id = "epilogue"\nsource = "latex/06Epilo.tex"\n+++\n\n' + converted, encoding="utf-8")
    diagram_dir = output_root / "diagrams" / "src"; diagram_dir.mkdir(parents=True, exist_ok=True)
    for identifier, source_text in state.diagram_sources.items(): (diagram_dir / f"{identifier}.tex").write_text(source_text, encoding="utf-8")
    return {"labels":state.label_records,"index":state.index_records,"diagrams":sorted(state.diagram_sources),"figures":figures,"sections":[]}


CONVERTERS = {
    "basic-topology": (convert_topology, 2),
}

GENERATED_CONTENT_DIRS = (
    "preface",
    "epilogue",
    "sets",
    "vector-spaces",
    "multilinear-algebra",
    "linear-algebra-without-division",
    "linear-algebra-over-r-and-c",
)

def clean_generated(output_root: Path) -> None:
    for name in GENERATED_CONTENT_DIRS:
        shutil.rmtree(output_root / "content" / name, ignore_errors=True)
    shutil.rmtree(output_root / "diagrams", ignore_errors=True)


def convert_all(output_root: Path) -> dict[str, object]:
    reports: dict[str, object] = {}
    for name, (converter, _) in CONVERTERS.items():
        reports[name] = converter(output_root)
    return reports


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("chapter", choices=["all", *CONVERTERS], help="conversion profile")
    parser.add_argument("--write", action="store_true", help="write into the repository instead of a temporary preview")
    parser.add_argument("--report", type=Path, help="write conversion metadata as JSON")
    args = parser.parse_args()

    if args.chapter == "all":
        converter = convert_all
        description = "all manuscript content"
    else:
        converter, chapter_number = CONVERTERS[args.chapter]
        description = f"Chapter {chapter_number}"

    if args.write:
        output_root = ROOT
        if args.chapter == "all":
            clean_generated(output_root)
        report = converter(output_root)
        print(f"converted {description} into {output_root}")
        if args.report:
            args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            print(f"wrote conversion report to {args.report}")
    else:
        with tempfile.TemporaryDirectory(prefix="linalg-conversion-") as temporary:
            output_root = Path(temporary)
            report = converter(output_root)
            print(f"preview generated under {output_root}")
            for path in sorted(output_root.rglob("*")):
                if path.is_file():
                    print(path.relative_to(output_root))
            if args.report:
                args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
