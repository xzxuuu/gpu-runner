#!/usr/bin/env python3
"""Build an exact word-by-multiset coverage matrix for the next paid run."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from export_winter_frontier import BLOG, CORE, VIDEO, frontier, prior_multisets

SCHEMA = "puzzlegpu.word-coverage/v1"


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def build() -> dict[str, object]:
    prior, sources = prior_multisets()
    novel, frontier_report = frontier()
    raw = set(novel) | (prior & {
        words for words in prior if "winter" in words and set(CORE) <= set(words)
    })
    # Reconstruct the raw frontier from its exact novel/prior partition. The
    # intersection above can include unrelated winter models, so retain only
    # the counts that satisfy one of this exporter's two source allocations.
    blog = set(BLOG)
    video = set(VIDEO)

    def in_frontier(words: tuple[str, ...]) -> bool:
        values = set(words)
        extras = values - set(CORE) - {"winter"}
        literal = len(extras & blog) == 3 and len(extras & video) == 3
        derived = (
            "possible" in extras
            and len((extras - {"possible"}) & (blog - {"possible"})) == 3
            and len((extras - {"possible"}) & video) == 2
        )
        return len(words) == 12 and len(values) == 12 and (literal or derived)

    raw = {words for words in raw if in_frontier(words)}
    overlap = raw & prior
    if len(raw) != frontier_report["raw_unique_sets"] or len(overlap) != frontier_report["prior_overlap"]:
        raise ValueError("frontier reconstruction disagrees with exporter")
    tracked = (*CORE, "winter", *BLOG, *VIDEO)
    rows = []
    for word in dict.fromkeys(tracked):
        rows.append({
            "word": word,
            "completed_unique_multisets": sum(word in words for words in prior),
            "frontier_raw_multisets": sum(word in words for words in raw),
            "frontier_already_completed": sum(word in words for words in overlap),
            "frontier_novel_multisets": sum(word in words for words in novel),
        })
    body: dict[str, object] = {
        "schema": SCHEMA,
        "unit": "unique canonical 12-word multiset (not an ordered mnemonic)",
        "contract": {
            "anchors": {"dutch": 1, "fog": 5, "parrot": 12},
            "mandatory": ["fiber", "fork", "winter"],
            "source_split": [6, 6],
        },
        "summary": {
            "completed_unique_multisets": len(prior),
            "frontier_raw_multisets": frontier_report["raw_unique_sets"],
            "frontier_already_completed": frontier_report["prior_overlap"],
            "frontier_novel_multisets": frontier_report["novel_sets"],
            "frontier_novel_orders": len(novel) * 362_880,
        },
        "source_artifacts": sources,
        "words": rows,
    }
    return {"matrix_id": f"wordcoverage_{hashlib.sha256(canonical(body)).hexdigest()[:24]}", **body}


def markdown(report: dict[str, object]) -> str:
    summary = report["summary"]
    assert isinstance(summary, dict)
    rows = report["words"]
    assert isinstance(rows, list)
    lines = [
        "# Exact word coverage for the winter frontier",
        "",
        f"Matrix ID: `{report['matrix_id']}`",
        "",
        "Counts are unique canonical 12-word multisets, not ordered mnemonic attempts. "
        "The paid manifest expands each novel row to 362,880 anchored orders.",
        "",
        f"- Previously completed unique multisets: {summary['completed_unique_multisets']:,}",
        f"- Raw winter frontier: {summary['frontier_raw_multisets']:,}",
        f"- Exact prior overlap removed: {summary['frontier_already_completed']:,}",
        f"- Novel winter frontier: {summary['frontier_novel_multisets']:,}",
        f"- Novel anchored orders: {summary['frontier_novel_orders']:,}",
        "",
        "| word | completed | raw frontier | overlap removed | novel frontier |",
        "|---|---:|---:|---:|---:|",
    ]
    for row in rows:
        assert isinstance(row, dict)
        lines.append(
            f"| {row['word']} | {row['completed_unique_multisets']:,} | "
            f"{row['frontier_raw_multisets']:,} | {row['frontier_already_completed']:,} | "
            f"{row['frontier_novel_multisets']:,} |"
        )
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", type=Path, default=ROOT / "docs/word-coverage-winter.json")
    parser.add_argument("--markdown", type=Path, default=ROOT / "docs/word-coverage-winter.md")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    report = build()
    json_text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    markdown_text = markdown(report)
    if args.check:
        if args.json.read_text() != json_text or args.markdown.read_text() != markdown_text:
            raise SystemExit("coverage outputs are stale")
    else:
        args.json.write_text(json_text)
        args.markdown.write_text(markdown_text)
    print(json.dumps({"status": "ok", **report["summary"], "matrix_id": report["matrix_id"]}, indent=2))


if __name__ == "__main__":
    main()
