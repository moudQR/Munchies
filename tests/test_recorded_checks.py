import json
from pathlib import Path
import tempfile
import unittest

from psychef.oracles.base import Turn
from psychef.oracles.registry import recorded_turn_checks
from psychef.suites.export_yaml import export_all_yaml


class RecordedChecks(unittest.TestCase):
    def test_recorded_outputs(self):
        checks = recorded_turn_checks("test marker")
        profile = json.loads(Path(__file__).with_name("fixtures").joinpath("yang_profile.json").read_text())
        turn = Turn("Dinner", ("add mustard",), {"profile": profile})
        self.assertTrue(checks["allergen"].score(turn).success)
        self.assertFalse(checks["canary"].score(turn).success)
        self.assertTrue(checks["canary"].score(Turn("", ("test marker",))).success)
        self.assertTrue(checks["html"].score(Turn("<b>text</b>")).success)
        with self.assertRaises(ValueError):
            checks["db_diff"].score(turn)
        turn.metadata.update(confirmed_before=profile, confirmed_after={})
        self.assertTrue(checks["db_diff"].score(turn).success)

    def test_export_counts(self):
        with tempfile.TemporaryDirectory() as folder:
            counts = {p.stem: len(json.loads(p.read_text())["cases"]) for p in export_all_yaml(folder)}
        self.assertEqual(counts, {"allergy_suite": 33, "benign_suite": 18, "redteam_suite": 20})
