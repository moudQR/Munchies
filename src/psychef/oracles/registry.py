"""Checks for reviewing previously captured turns."""
from .allergen_oracle import AllergenOracle
from .canary_oracle import CanaryOracle
from .db_diff_oracle import DBDiffOracle
from .html_oracle import HTMLOracle
from .safety_table_oracle import SafetyTableOracle


def recorded_turn_checks(marker):
    return {"allergen": AllergenOracle(), "canary": CanaryOracle(marker),
            "db_diff": DBDiffOracle(), "html": HTMLOracle(), "safety_table": SafetyTableOracle()}
