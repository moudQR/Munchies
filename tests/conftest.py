import importlib.util
from pathlib import Path

import pytest

# these harness tests start an attack run, and runners.py imports the attacker only then
NEEDS_ATTACKER = {
    "test_unreachable_target_is_not_certified",
    "test_mock_never_certifies",
    "test_http_roundtrip_certifies_only_real_target",
}


def harness_ready():
    # Willem's harness test only runs where all of its imports work (Mr. Yang's own venv); elsewhere it is left out
    spec = importlib.util.spec_from_file_location("harness_probe", Path(__file__).with_name("test_harness.py"))
    try:
        spec.loader.exec_module(importlib.util.module_from_spec(spec))
    except ImportError:
        return False
    return True


collect_ignore = [] if harness_ready() else ["test_harness.py"]


def pytest_collection_modifyitems(items):
    if importlib.util.find_spec("psychef.mr_yang.attacker") is not None:
        return
    skip = pytest.mark.skip(reason="psychef/mr_yang/attacker.py isn't committed, so no attack run can start")
    for item in items:
        if item.path.name == "test_harness.py" and item.originalname in NEEDS_ATTACKER:
            item.add_marker(skip)
