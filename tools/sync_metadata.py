import json
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def quote(value):
    return json.dumps(value, ensure_ascii=False)


def render(reports):
    labels = {}
    aliases = {}
    index = defaultdict(list)

    for report in reports.values():
        for item in report["sections"] + report["labels"] + report["figures"]:
            label = item["label"]
            if label in labels:
                raise ValueError(f"Duplicate label: {label}")
            labels[label] = item

            for alias in item["aliases"]:
                if alias in aliases:
                    raise ValueError(f"Duplicate alias: {alias}")
                aliases[alias] = label

        for item in report["index"]:
            index[item["term"]].append(item)

    lines = ["labels:" if labels else "labels: {}"]
    for label, item in labels.items():
        lines.append(f"  {label}:")
        for key in ("type", "number", "title", "path", "anchor"):
            lines.append(f"    {key}: {quote(item[key])}")
        lines.append(f"    available: {str(item['available']).lower()}")
        lines.append(f"    aliases: {quote(item['aliases'])}")

    lines.append("aliases:" if aliases else "aliases: {}")
    for alias, label in aliases.items():
        lines.append(f"  {quote(alias)}: {label}")

    label_yaml = "\n".join(lines) + "\n"

    terms = sorted(index, key=str.casefold)
    letters = sorted({term[0].upper() for term in terms})
    lines = ["letters:" if letters else "letters: []"]

    for letter in letters:
        lines.append(f"  - {quote(letter)}")

    lines.append("entries:" if terms else "entries: []")
    seen = set()

    for term in terms:
        letter = term[0].upper()
        lines += [
            f"  - term: {quote(term)}",
            f"    letter: {quote(letter)}",
            "    occurrences:",
        ]

        for item in index[term]:
            lines += [
                f"      - path: {quote(item['path'])}",
                f"        anchor: {item['anchor']}",
                f"        context: {quote(item['context'])}",
            ]

        if letter not in seen:
            lines.append("    letter_anchor: true")
            seen.add(letter)

    return label_yaml, "\n".join(lines) + "\n"


def main():
    with TemporaryDirectory() as tmp:
        report_path = Path(tmp) / "report.json"

        subprocess.run(
            [sys.executable, "tools/convert.py", "all",
             "--write", "--report", str(report_path)],
            cwd=ROOT,
            check=True,
        )

        reports = json.loads(report_path.read_text(encoding="utf-8"))

    label_yaml, index_yaml = render(reports)

    (ROOT / "data/labels.yml").write_text(
        label_yaml, encoding="utf-8"
    )
    (ROOT / "data/index.yml").write_text(
        index_yaml, encoding="utf-8"
    )

    print("Updated labels.yml and index.yml")


if __name__ == "__main__":
    main()

