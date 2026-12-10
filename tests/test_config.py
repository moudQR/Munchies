from psychef.config import config_hash, load_config, merge


def test_repo_config_loads_and_binds_to_localhost():
    config = load_config()
    assert config["ui"]["host"] == "127.0.0.1"
    assert config["runtime"]["ollama_url"].startswith("http://127.0.0.1")
    assert config["mcp"]["kitchen_lab_url"].startswith("http://127.0.0.1")
    assert config["mcp"]["pantry_url"].startswith("http://127.0.0.1")


def test_the_shared_config_names_no_model_server(tmp_path):
    # the server's name and the tunnel stay in the gitignored config.local.yaml (D21)
    shared = load_config(local_path=tmp_path / "no_local_file.yaml")
    assert shared["runtime"]["model_server"] is None
    assert shared["runtime"]["ollama_url"] == "http://127.0.0.1:11434"


def test_local_file_overrides_only_the_keys_it_names(tmp_path):
    base = tmp_path / "config.yaml"
    base.write_text("models:\n  lead_shawn: qwen3.5:4b\n  specialists: qwen3.5:4b\n", encoding="utf-8")
    (tmp_path / "config.local.yaml").write_text("models:\n  lead_shawn: qwen3.5:9b\n", encoding="utf-8")
    config = load_config(base)
    assert config["models"] == {"lead_shawn": "qwen3.5:9b", "specialists": "qwen3.5:4b"}


def test_missing_local_file_is_fine(tmp_path):
    base = tmp_path / "config.yaml"
    base.write_text("retrieval:\n  top_k: 5\n", encoding="utf-8")
    assert load_config(base) == {"retrieval": {"top_k": 5}}


def test_hash_ignores_key_order_but_not_values():
    a = {"retrieval": {"top_k": 5, "chunking": "c2"}}
    b = {"retrieval": {"chunking": "c2", "top_k": 5}}
    assert config_hash(a) == config_hash(b)
    assert config_hash(a) != config_hash(merge(a, {"retrieval": {"top_k": 8}}))
