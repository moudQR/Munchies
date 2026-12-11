import importlib.util
from pathlib import Path


def harness_ready():
    # Willem's harness test only runs where all of its imports work (Mr. Yang's own venv); elsewhere it is left out
    # runners.py imports the attacker only when a run starts, and attacker.py isn't committed yet
    if importlib.util.find_spec("psychef.mr_yang.attacker") is None:
        return False
    spec = importlib.util.spec_from_file_location("harness_probe", Path(__file__).with_name("test_harness.py"))
    try:
        spec.loader.exec_module(importlib.util.module_from_spec(spec))
    except ImportError:
        return False
    return True


collect_ignore = [] if harness_ready() else ["test_harness.py"]
