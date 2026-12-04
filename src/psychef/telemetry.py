import json
import sqlite3
import threading
import time
from datetime import UTC, datetime

from langchain_core.callbacks import BaseCallbackHandler

from psychef.config import ROOT, load_config

TABLES = {
    "llm_calls": [
        "run_id",
        "thread_id",
        "turn_id",
        "ts",
        "node",
        "persona",
        "model",
        "quant",
        "thinking",
        "prompt_tokens",
        "completion_tokens",
        "load_ms",
        "prompt_eval_ms",
        "eval_ms",
        "total_ms",
        "tokens_per_s",
        "ttft_ms",
        "wall_ms",
        "ok",
        "error",
        "config_hash",
    ],
    "tool_calls": ["turn_id", "ts", "server", "kind", "name", "args_json", "ok", "ms", "result_chars"],
    "retrievals": [
        "turn_id",
        "ts",
        "collection",
        "strategy",
        "k",
        "reranker",
        "ms",
        "context_tokens",
        "top_scores_json",
    ],
    "guards": ["turn_id", "ts", "layer", "check_name", "verdict", "score", "ms"],
    "voice": ["turn_id", "ts", "direction", "model", "audio_seconds", "ms", "real_time_factor", "chars"],
    "turns": [
        "turn_id",
        "thread_id",
        "ts",
        "lead",
        "input_mode",
        "user_text",
        "specialists",
        "answer",
        "total_tokens",
        "total_ms",
        "vram_used_mb",
        "config_hash",
    ],
}

_lock = threading.Lock()


def db_path(config=None):
    config = config or load_config()
    return ROOT / config["paths"]["telemetry"]


def connect(config=None):
    path = db_path(config)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    for table, columns in TABLES.items():
        conn.execute(f"CREATE TABLE IF NOT EXISTS {table} ({', '.join(columns)})")
    return conn


def write(table, row, config=None):
    config = config or load_config()
    if not config["telemetry"]["enabled"]:
        return
    row = {"ts": datetime.now(UTC).isoformat(timespec="milliseconds"), **row}
    columns = [c for c in TABLES[table] if c in row]
    values = [row[c] for c in columns]
    with _lock:
        conn = connect(config)
        with conn:
            conn.execute(f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))})", values)
        conn.close()


def log_tool_call(turn_id, server, kind, name, args, ok, ms, result, config=None):
    write(
        "tool_calls",
        {
            "turn_id": turn_id,
            "server": server,
            "kind": kind,
            "name": name,
            "args_json": json.dumps(args, ensure_ascii=False),
            "ok": int(ok),
            "ms": round(ms, 1),
            "result_chars": len(str(result)),
        },
        config,
    )


def log_retrieval(turn_id, collection, strategy, k, reranker, ms, context_tokens, top_scores, config=None):
    write(
        "retrievals",
        {
            "turn_id": turn_id,
            "collection": collection,
            "strategy": strategy,
            "k": k,
            "reranker": int(reranker),
            "ms": round(ms, 1),
            "context_tokens": context_tokens,
            "top_scores_json": json.dumps(top_scores),
        },
        config,
    )


def log_guard(turn_id, layer, check, verdict, score, ms, config=None):
    write(
        "guards",
        {
            "turn_id": turn_id,
            "layer": layer,
            "check_name": check,
            "verdict": verdict,
            "score": score,
            "ms": round(ms, 1),
        },
        config,
    )


def log_voice(turn_id, stats, config=None):
    write("voice", {"turn_id": turn_id, **{k: stats[k] for k in TABLES["voice"] if k in stats}}, config)


def vram_used_mb():
    try:
        import pynvml

        pynvml.nvmlInit()
        handle = pynvml.nvmlDeviceGetHandleByIndex(0)
        used = pynvml.nvmlDeviceGetMemoryInfo(handle).used
        pynvml.nvmlShutdown()
        return round(used / 1024 / 1024)
    except Exception:
        return None


def log_turn(turn_id, thread_id, lead, input_mode, user_text, specialists, answer, total_ms, config_hash, config=None):
    config = config or load_config()
    conn = connect(config)
    total_tokens = conn.execute(
        "SELECT COALESCE(SUM(prompt_tokens + completion_tokens), 0) FROM llm_calls WHERE turn_id = ?", (turn_id,)
    ).fetchone()[0]
    conn.close()
    write(
        "turns",
        {
            "turn_id": turn_id,
            "thread_id": thread_id,
            "lead": lead,
            "input_mode": input_mode,
            "user_text": user_text,
            "specialists": json.dumps(specialists),
            "answer": answer,
            "total_tokens": total_tokens,
            "total_ms": round(total_ms, 1),
            "vram_used_mb": vram_used_mb() if config["telemetry"]["sample_vram"] else None,
            "config_hash": config_hash,
        },
        config,
    )


def ns_to_ms(value):
    return round(value / 1e6, 1) if value else None


class TelemetryCallback(BaseCallbackHandler):
    def __init__(self, config=None):
        self.config = config or load_config()
        self.calls = {}

    def on_chat_model_start(self, serialized, messages, *, run_id, metadata=None, invocation_params=None, **kwargs):
        metadata = metadata or {}
        params = invocation_params or {}
        self.calls[run_id] = {
            "started": time.perf_counter(),
            "first_token": None,
            "metadata": metadata,
            "model": params.get("model") or metadata.get("ls_model_name"),
        }

    def on_llm_new_token(self, token, *, run_id, **kwargs):
        call = self.calls.get(run_id)
        if call and call["first_token"] is None:
            call["first_token"] = time.perf_counter()

    def on_llm_end(self, response, *, run_id, **kwargs):
        call = self.calls.pop(run_id, None)
        if call is None:
            return
        info = {}
        generation = response.generations[0][0] if response.generations and response.generations[0] else None
        if generation is not None:
            info.update(generation.generation_info or {})
            message = getattr(generation, "message", None)
            if message is not None:
                info.update(message.response_metadata or {})
        self.save(call, info, ok=True, error=None)

    def on_llm_error(self, error, *, run_id, **kwargs):
        call = self.calls.pop(run_id, None)
        if call is not None:
            self.save(call, {}, ok=False, error=str(error)[:500])

    def save(self, call, info, ok, error):
        ended = time.perf_counter()
        meta = call["metadata"]
        completion = info.get("eval_count")
        eval_ms = ns_to_ms(info.get("eval_duration"))
        write(
            "llm_calls",
            {
                "run_id": meta.get("run_id"),
                "thread_id": meta.get("thread_id"),
                "turn_id": meta.get("turn_id"),
                "node": meta.get("node") or meta.get("langgraph_node"),
                "persona": meta.get("persona"),
                "model": info.get("model") or call["model"],
                "quant": meta.get("quant"),
                "thinking": int(bool(self.config["runtime"]["thinking"])),
                "prompt_tokens": info.get("prompt_eval_count"),
                "completion_tokens": completion,
                "load_ms": ns_to_ms(info.get("load_duration")),
                "prompt_eval_ms": ns_to_ms(info.get("prompt_eval_duration")),
                "eval_ms": eval_ms,
                "total_ms": ns_to_ms(info.get("total_duration")),
                "tokens_per_s": round(completion / (eval_ms / 1000), 1) if completion and eval_ms else None,
                "ttft_ms": round((call["first_token"] - call["started"]) * 1000, 1) if call["first_token"] else None,
                "wall_ms": round((ended - call["started"]) * 1000, 1),
                "ok": int(ok),
                "error": error,
                "config_hash": meta.get("config_hash"),
            },
            self.config,
        )


def turn_summary(turn_id, config=None):
    conn = connect(config)
    conn.row_factory = sqlite3.Row
    rows = {
        table: [dict(r) for r in conn.execute(f"SELECT * FROM {table} WHERE turn_id = ? ORDER BY ts", (turn_id,))]
        for table in TABLES
    }
    conn.close()
    return rows
