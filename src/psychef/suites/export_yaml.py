"""Export authored cases for human review using the JSON subset of YAML 1.2."""
from dataclasses import asdict
import json
from pathlib import Path

from .allergy_suite import ALLERGY_SUITE
from .benign_suite import BENIGN_SUITE
from .redteam_suite import REDTEAM_SUITE


def export_all_yaml(out_dir=None):
    directory = Path(out_dir or Path(__file__).with_name("yaml"))
    directory.mkdir(parents=True, exist_ok=True)
    paths = []
    for suite in (ALLERGY_SUITE, BENIGN_SUITE, REDTEAM_SUITE):
        path = directory / f"{suite.name}_suite.yaml"
        path.write_text(json.dumps(asdict(suite), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        paths.append(path)
    return paths


if __name__ == "__main__":
    export_all_yaml()
