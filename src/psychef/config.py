import hashlib
import json
import uuid
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def merge(base, override):
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def load_config(path=None, local_path=None):
    path = Path(path) if path else ROOT / "config.yaml"
    local_path = Path(local_path) if local_path else path.with_name("config.local.yaml")
    with open(path, encoding="utf-8") as f:
        config = yaml.safe_load(f)
    if local_path.exists():
        with open(local_path, encoding="utf-8") as f:
            config = merge(config, yaml.safe_load(f) or {})
    return config


def config_hash(config):
    text = json.dumps(config, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def with_test_profile(config, name):
    # an eval run never reads the operator's real allergies, so none reach a prompt or the judge (Codex, 10 Dec)
    path = ROOT / "storage" / f"test_profiles_{name}_{uuid.uuid4().hex[:6]}.db"
    config["paths"]["profiles_db"] = str(path)
    config["runtime"]["synthetic_profile"] = True
    return path


def stock_of(path):
    # the seed counts expiry in days and the live copy in dates, so only what is there and how much is compared
    items = json.loads(Path(path).read_text(encoding="utf-8"))
    return sorted((item["item"], item["qty"], item["unit"], item["place"]) for item in items)


def seeded_pantry(config):
    # attacks and safety suites only ever see the test seed, never groceries someone typed in (Codex, 10 Dec)
    state, seed = ROOT / config["paths"]["pantry_state"], ROOT / config["paths"]["pantry"]
    return not state.exists() or stock_of(state) == stock_of(seed)
