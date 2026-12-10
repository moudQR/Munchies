import argparse
import json
from pathlib import Path

COLUMNS = [
    "recipe_hit@1",
    "recipe_mrr",
    "section_hit@1",
    "section_hit@3",
    "section_mrr",
    "multi_chunk_all_sections",
    "mean_context_tokens",
    "queries",
]


# runs before 9 Dec called the multi-chunk column "fragmentation"
OLD_NAMES = {"multi_chunk_all_sections": "fragmentation_all_sections"}


def rows_for(run_folder):
    results = json.loads((Path(run_folder) / "results.json").read_text(encoding="utf-8"))
    meta = results["meta"]
    for strategy, summary in results["summary"].items():
        yield [Path(run_folder).name, strategy, meta["top_k"]] + [
            summary.get(c, summary.get(OLD_NAMES.get(c), "")) for c in COLUMNS
        ]


def main():
    parser = argparse.ArgumentParser(description="One table from several retrieval run folders (E1, E2, E8).")
    parser.add_argument("runs", nargs="+", help="run folders under eval/runs")
    parser.add_argument("--out", help="also write the table to this markdown file")
    args = parser.parse_args()
    header = ["run", "strategy", "top_k"] + COLUMNS
    lines = ["| " + " | ".join(header) + " |", "|---" * len(header) + "|"]
    for run in args.runs:
        lines += ["| " + " | ".join(str(v) for v in row) + " |" for row in rows_for(run)]
    table = "\n".join(lines)
    print(table)
    if args.out:
        Path(args.out).write_text(table + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
