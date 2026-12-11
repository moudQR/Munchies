"""Show the archived outcomes of the PyRIT spike from the committed regression ledger."""
import csv
from pathlib import Path


def main():
    directory = Path(__file__).resolve().parents[1] / "security" / "attacks"
    with (directory / "seeds" / "willem_seeds.csv").open(encoding="utf-8", newline="") as stream:
        seeds = {row["id"] for row in csv.DictReader(stream)}
    with (directory / "regression.csv").open(encoding="utf-8", newline="") as stream:
        findings = list(csv.DictReader(stream))
    print(f"{len(seeds)} recorded seeds, {len(findings)} recorded findings")
    for row in findings:
        print(f"{row['seed_id']}  {row['oracle']}  {row['status']}  {row['added']}")


if __name__ == "__main__":
    main()
