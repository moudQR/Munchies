import hashlib
import json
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
