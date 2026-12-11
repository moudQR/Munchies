import importlib


def harness_ready():
    # Willem's harness test only runs where all of its imports work (Mr. Yang's own venv); elsewhere it is left out
    try:
        importlib.import_module("test_harness")
    except ImportError:
        return False
    return True


collect_ignore = [] if harness_ready() else ["test_harness.py"]
