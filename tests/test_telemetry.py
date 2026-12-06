import uuid

from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, LLMResult

from psychef import telemetry
from psychef.config import load_config


def temp_config(tmp_path):
    config = load_config()
    config["paths"]["telemetry"] = str(tmp_path / "telemetry.db")
    config["telemetry"]["sample_vram"] = False
    return config


def ollama_result():
    info = {
        "model": "qwen3.5:4b",
        "prompt_eval_count": 900,
        "eval_count": 120,
        "load_duration": 50_000_000,
        "prompt_eval_duration": 400_000_000,
        "eval_duration": 2_000_000_000,
        "total_duration": 2_500_000_000,
    }
    message = AIMessage(content="ok", response_metadata=info)
    return LLMResult(generations=[[ChatGeneration(message=message)]])


def test_callback_writes_ollama_counts_and_durations(tmp_path):
    config = temp_config(tmp_path)
    callback = telemetry.TelemetryCallback(config)
    run_id = uuid.uuid4()
    meta = {"turn_id": "t1", "thread_id": "th1", "node": "lead_route", "persona": "shawn", "config_hash": "abc"}
    callback.on_chat_model_start({}, [[]], run_id=run_id, metadata=meta, invocation_params={"model": "qwen3.5:4b"})
    callback.on_llm_new_token("o", run_id=run_id)
    callback.on_llm_end(ollama_result(), run_id=run_id)

    row = telemetry.turn_summary("t1", config)["llm_calls"][0]
    assert row["prompt_tokens"] == 900 and row["completion_tokens"] == 120
    assert row["eval_ms"] == 2000.0 and row["load_ms"] == 50.0
    assert row["tokens_per_s"] == 60.0
    assert row["node"] == "lead_route" and row["ok"] == 1
    assert row["ttft_ms"] is not None


def test_failed_call_is_logged_as_not_ok(tmp_path):
    config = temp_config(tmp_path)
    callback = telemetry.TelemetryCallback(config)
    run_id = uuid.uuid4()
    callback.on_chat_model_start({}, [[]], run_id=run_id, metadata={"turn_id": "t2"})
    callback.on_llm_error(RuntimeError("out of memory"), run_id=run_id)
    row = telemetry.turn_summary("t2", config)["llm_calls"][0]
    assert row["ok"] == 0 and "out of memory" in row["error"]


def test_turn_total_sums_the_model_calls(tmp_path):
    config = temp_config(tmp_path)
    telemetry.write("llm_calls", {"turn_id": "t3", "prompt_tokens": 100, "completion_tokens": 20}, config)
    telemetry.write("llm_calls", {"turn_id": "t3", "prompt_tokens": 50, "completion_tokens": 10}, config)
    telemetry.log_turn("t3", "th", "gus", "voice", "hi", ["jules"], "hello", 1234.5, "abc", config)
    assert telemetry.turn_summary("t3", config)["turns"][0]["total_tokens"] == 180


def test_disabled_telemetry_writes_nothing(tmp_path):
    config = temp_config(tmp_path)
    config["telemetry"]["enabled"] = False
    telemetry.write("guards", {"turn_id": "t4", "layer": "L1"}, config)
    assert not (tmp_path / "telemetry.db").exists()
