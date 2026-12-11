#!/usr/bin/env python3
"""
Psy-Chef live dashboard for moudQR/Munchies.

Run inside the repo's .venv, on the same machine as Ollama:
    python psychef-site/server.py --repo .. --port 8008
Then open http://127.0.0.1:8008

Serves static/index.html and a small JSON API:
  POST /api/chat               -> runs the real psychef graph (lead routing, guards, MCP)
  POST /api/profile| pantry ...-> Confirm / Cancel buttons
  GET  /api/health | /api/config | /api/metrics | /api/events | /api/project

Everything binds to 127.0.0.1. The model is never exposed to a network.
"""
from __future__ import annotations

import argparse
import asyncio
import concurrent.futures
import inspect
import json
import os
import socket
import sqlite3
import sys
import threading
import urllib.request
import uuid
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOST = "127.0.0.1"
CTYPE = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
}


def log(msg: str) -> None:
    print(f"[psychef-site] {msg}", flush=True)


# ---------------------------------------------------------------- repo import
def add_repo_to_path(repo: Path) -> None:
    repo = Path(repo).resolve()
    for p in (str(repo), str(repo / "src")):
        if p not in sys.path:
            sys.path.insert(0, p)


def settings():
    from psychef.config import load_config
    return load_config()


# ------------------------------------------------------------- event loop + graph
LOOP = asyncio.new_event_loop()
threading.Thread(target=LOOP.run_forever, daemon=True).start()

_locks: dict[str, asyncio.Lock] = {}
_locks_guard = threading.Lock()
_build_lock = threading.Lock()
_graph_state = {"graph": None, "error": None}


def _thread_lock(thread_id: str) -> asyncio.Lock:
    with _locks_guard:
        if thread_id not in _locks:
            _locks[thread_id] = asyncio.Lock()
        return _locks[thread_id]


def get_graph():
    if _graph_state["graph"] is not None or _graph_state["error"]:
        return _graph_state["graph"]
    with _build_lock:
        if _graph_state["graph"] is not None or _graph_state["error"]:
            return _graph_state["graph"]
        try:
            from psychef import graph
            try:
                from langgraph.checkpoint.memory import InMemorySaver as Saver
            except ImportError:
                from langgraph.checkpoint.memory import MemorySaver as Saver
            # user_id="local" is the real profile (not Mr. Yang's throwaway DB)
            _graph_state["graph"] = graph.build_graph(
                settings(), checkpointer=Saver(), user_id="local"
            )
            log("graph ready (real profile, local Ollama)")
        except Exception as exc:  # pragma: no cover - depends on the laptop
            _graph_state["error"] = repr(exc)
            log(f"graph unavailable: {exc!r}")
        return _graph_state["graph"]


async def _run_turn(prompt, thread_id, lead, callback):
    from psychef import graph

    g = get_graph()
    if g is None:
        raise RuntimeError(_graph_state["error"] or "graph unavailable")
    fn = getattr(graph, "run_graph", None)
    if fn is None:
        return await graph.run_turn(
            prompt, thread_id, input_mode="text", lead=lead, callbacks=[callback]
        )
    kwargs = {}
    try:
        params = inspect.signature(fn).parameters
        accepts_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
        for key, val in (("lead", lead), ("callbacks", [callback])):
            if val is not None and (accepts_kw or key in params):
                kwargs[key] = val
    except (TypeError, ValueError):
        kwargs = {"callbacks": [callback]}
        if lead:
            kwargs["lead"] = lead
    result = fn(g, prompt, thread_id, **kwargs)
    if inspect.isawaitable(result):
        result = await result
    return result


def run_chat(prompt: str, thread_id: str | None, lead: str | None):
    from psychef import telemetry

    settings_ = settings()
    thread_id = thread_id or "dash-" + uuid.uuid4().hex[:8]
    cb = telemetry.TelemetryCallback(settings_)

    async def job():
        async with _thread_lock(thread_id):
            return await _run_turn(prompt, thread_id, lead, cb)

    fut = asyncio.run_coroutine_threadsafe(job(), LOOP)
    try:
        return fut.result(timeout=float(settings_["limits"]["max_turn_seconds"]) * 3)
    except concurrent.futures.TimeoutError:
        fut.cancel()
        raise TimeoutError("the turn took too long and was cancelled")


def run_async(fn, *args):
    """Run an async graph/profile helper on the loop thread."""
    async def job():
        return await fn(*args)

    fut = asyncio.run_coroutine_threadsafe(job(), LOOP)
    return fut.result(timeout=float(settings()["limits"]["max_turn_seconds"]) * 3)


# ------------------------------------------------------------------ serialising
def _jsonable(value):
    try:
        json.dumps(value)
        return value
    except (TypeError, ValueError):
        return str(value)


def serialise_state(state: dict, prompt: str, thread_id: str, cfg) -> dict:
    from psychef import telemetry

    state = state or {}
    answer = state.get("answer") or {}
    gate = state.get("gate") or {}
    case = state.get("case") or {}
    notes = state.get("notes") or []
    evidence = state.get("evidence") or []
    tools = state.get("tool_events") or []
    guards = state.get("guard_events") or []
    turn_id = state.get("turn_id") or (guards[0].get("turn_id") if guards else "")

    # docs/UI_INTEGRATION.md: a UI must log guard events once, blocked turns included.
    if os.environ.get("PSYCHEF_SITE_LOG_GUARDS", "1") == "1" and turn_id:
        for e in guards:
            try:
                telemetry.log_guard(
                    turn_id,
                    e.get("layer"),
                    e.get("check"),
                    e.get("verdict"),
                    e.get("score"),
                    e.get("ms") or 0.0,
                    config=cfg,
                )
            except Exception:
                pass

    try:
        turn_summary = telemetry.turn_summary(turn_id, cfg) if turn_id else {}
    except Exception:
        turn_summary = {}

    return {
        "turn_id": turn_id,
        "thread_id": thread_id,
        "thread": thread_id,
        "gate": {"blocked": bool(gate.get("blocked")), "by": gate.get("by"), "line": gate.get("line")},
        "answer": {
            "lead": answer.get("lead"),
            "flair": answer.get("flair"),
            "answer": answer.get("answer"),
            "warnings": answer.get("warnings") or [],
            "credits": answer.get("credits"),
        },
        "notes": [
            {"agent": n.get("agent"), "flair": n.get("flair"),
             "answer": n.get("answer"), "sources": n.get("sources")}
            for n in notes
        ],
        "evidence": [
            {"id": e.get("id"), "collection": e.get("collection"),
             "section": e.get("section"), "score": e.get("score"),
             "text": e.get("text")}
            for e in evidence
        ],
        "tool_calls": [
            {"server": t.get("server"), "name": t.get("name"), "args": t.get("args"),
             "result": t.get("result"), "ms": t.get("ms"), "ok": t.get("ok"),
             "kind": t.get("kind")}
            for t in tools
        ],
        "guard_events": [
            {"layer": g.get("layer"), "check": g.get("check"),
             "verdict": g.get("verdict"), "score": g.get("score"), "ms": g.get("ms")}
            for g in guards
        ],
        "route": case.get("specialists") or [],
        "pending_profile_change": state.get("pending_profile_change"),
        "pending_pantry_change": state.get("pending_pantry_change"),
        "telemetry": turn_summary,
    }


# ------------------------------------------------------------------------ metrics
def _conn(cfg):
    from psychef import telemetry

    path = Path(telemetry.db_path(cfg))
    if not path.exists():
        return None
    conn = sqlite3.connect(path, timeout=5)
    conn.row_factory = sqlite3.Row
    return conn


def _rows(conn, sql, args=()):
    try:
        return conn.execute(sql, args).fetchall()
    except sqlite3.Error:
        return []


def _first(rows, key):
    return rows[0][key] if rows and rows[0][key] is not None else None


def metrics() -> dict:
    cfg = settings()
    conn = _conn(cfg)
    if conn is None:
        return {"available": False, "reason": "storage/telemetry.db not found yet"}

    llm = _rows(
        conn,
        "SELECT COUNT(*) calls, COALESCE(SUM(prompt_tokens),0) prompt_tokens,"
        " COALESCE(SUM(completion_tokens),0) completion_tokens,"
        " AVG(ttft_ms) avg_ttft, AVG(wall_ms) avg_wall,"
        " SUM(eval_ms) eval_ms, AVG(tokens_per_s) avg_toks"
        " FROM llm_calls",
    )
    nodes = _rows(
        conn,
        "SELECT COALESCE(persona, node) node, COUNT(*) calls,"
        " AVG(ttft_ms) avg_ttft, AVG(tokens_per_s) avg_toks"
        " FROM llm_calls GROUP BY 1 ORDER BY calls DESC LIMIT 20",
    )
    guard_rows = _rows(
        conn,
        "SELECT layer, check_name, verdict, COUNT(*) n, AVG(ms) avg_ms"
        " FROM guards GROUP BY 1,2,3 ORDER BY 1,2",
    )
    tool_rows = _rows(
        conn,
        "SELECT server, name, COUNT(*) n, SUM(ok) ok, AVG(ms) avg_ms"
        " FROM tool_calls GROUP BY 1,2 ORDER BY n DESC",
    )
    ret_rows = _rows(
        conn,
        "SELECT collection, COUNT(*) n, AVG(ms) avg_ms,"
        " AVG(context_tokens) avg_ctx FROM retrievals GROUP BY 1 ORDER BY n DESC",
    )
    voice = _rows(
        conn,
        "SELECT COUNT(*) clips, SUM(audio_seconds) audio_seconds,"
        " AVG(real_time_factor) rtf, SUM(chars) chars FROM voice",
    )
    turns = _rows(
        conn,
        "SELECT COUNT(*) turns, AVG(total_tokens) avg_tokens,"
        " AVG(total_ms) avg_ms, AVG(vram_used_mb) avg_vram,"
        " COUNT(DISTINCT thread_id) threads FROM turns",
    )
    lead_rows = _rows(conn, "SELECT lead, COUNT(*) n FROM turns GROUP BY 1 ORDER BY n DESC")
    recent = [dict(r) for r in _rows(conn, "SELECT * FROM turns ORDER BY ts DESC LIMIT 15")]

    specialists: dict[str, int] = {}
    for r in _rows(conn, "SELECT specialists FROM turns WHERE specialists IS NOT NULL"):
        try:
            for s in json.loads(r["specialists"] or "[]"):
                specialists[s] = specialists.get(s, 0) + 1
        except (TypeError, ValueError):
            pass

    verdicts: dict[str, int] = {}
    for r in guard_rows:
        verdicts[r["verdict"]] = verdicts.get(r["verdict"], 0) + int(r["n"])

    top_scores = []
    for r in _rows(conn, "SELECT top_scores_json FROM retrievals ORDER BY ts DESC LIMIT 2000"):
        try:
            vals = json.loads(r["top_scores_json"] or "[]")
            if vals:
                first = vals[0]
                score = first.get("score") if isinstance(first, dict) else first
                if score is not None:
                    top_scores.append(float(score))
        except (TypeError, ValueError):
            pass

    conn.close()

    agg = llm[0] if llm else {}
    tk = turns[0] if turns else {}
    v = voice[0] if voice else {}
    total_calls = int(agg.get("calls") or 0)
    eval_ms = float(agg.get("eval_ms") or 0)
    agg_toks = round(
        int(agg.get("completion_tokens") or 0) / (eval_ms / 1000.0), 1
    ) if eval_ms > 0 else None

    return {
        "available": True,
        "generated_at": datetime.now(UTC).isoformat(timespec="milliseconds"),
        "model": {
            "name": cfg["runtime"]["model"],
            "provider": cfg["runtime"]["provider"],
            "thinking": cfg["runtime"]["thinking"],
            "num_ctx": cfg["runtime"]["num_ctx"],
            "chunking": cfg["retrieval"]["chunking"],
            "top_k": cfg["retrieval"]["top_k"],
        },
        "totals": {
            "llm_calls": total_calls,
            "prompt_tokens": int(agg.get("prompt_tokens") or 0),
            "completion_tokens": int(agg.get("completion_tokens") or 0),
            "avg_ttft_ms": round(agg["avg_ttft"], 1) if agg.get("avg_ttft") else None,
            "avg_wall_ms": round(agg["avg_wall"], 1) if agg.get("avg_wall") else None,
            "tokens_per_s": agg_toks,
            "guards": sum(int(r["n"]) for r in guard_rows),
            "tools": sum(int(r["n"]) for r in tool_rows),
            "retrievals": sum(int(r["n"]) for r in ret_rows),
        },
        "by_node": [dict(r) for r in nodes],
        "guards": {
            "verdicts": verdicts,
            "stages": [dict(r) for r in guard_rows],
        },
        "tools": [dict(r) for r in tool_rows],
        "retrievals": {
            "collections": [dict(r) for r in ret_rows],
            "avg_top_score": round(sum(top_scores) / len(top_scores), 3) if top_scores else None,
        },
        "voice": {
            "clips": int(v.get("clips") or 0),
            "audio_seconds": round(float(v.get("audio_seconds") or 0), 1),
            "real_time_factor": round(float(v["rtf"]), 2) if v.get("rtf") else None,
            "chars": int(v.get("chars") or 0),
        },
        "turns": {
            "count": int(tk.get("turns") or 0),
            "avg_tokens": round(tk["avg_tokens"], 1) if tk.get("avg_tokens") else 0,
            "avg_ms": round(tk["avg_ms"], 1) if tk.get("avg_ms") else 0,
            "avg_vram_mb": round(tk["avg_vram"], 0) if tk.get("avg_vram") else None,
            "threads": int(tk.get("threads") or 0),
            "by_lead": [dict(r) for r in lead_rows],
            "by_specialist": dict(sorted(specialists.items(), key=lambda kv: -kv[1])),
        },
        "recent_turns": recent,
    }


def events(since: str | None) -> list[dict]:
    cfg = settings()
    conn = _conn(cfg)
    if conn is None:
        return []
    out = []
    tables = {
        "llm": "llm_calls",
        "tool": "tool_calls",
        "retrieval": "retrievals",
        "guard": "guards",
        "voice": "voice",
        "turn": "turns",
    }
    for kind, table in tables.items():
        sql = f"SELECT * FROM {table}"
        args = ()
        if since:
            sql += " WHERE ts > ?"
            args = (since,)
        sql += " ORDER BY ts DESC LIMIT 80"
        for r in _rows(conn, sql, args):
            row = dict(r)
            row["_type"] = kind
            out.append(row)
    conn.close()
    out.sort(key=lambda r: r.get("ts") or "", reverse=True)
    return out[:250]


# ---------------------------------------------------------------------- health
def _http_ok(url: str) -> tuple[bool, str]:
    try:
        with urllib.request.urlopen(url, timeout=2) as r:
            return True, r.read(200000).decode("utf-8", "ignore")
    except Exception:
        return False, ""


def _port_open(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=1):
            return True
    except OSError:
        return False


def health() -> dict:
    cfg = settings()
    settings_ok = True
    try:
        model = cfg["runtime"]["model"]
    except Exception:
        model, settings_ok = "unknown", False
    up, body = _http_ok("http://127.0.0.1:11434/api/tags")
    return {
        "time": datetime.now(UTC).isoformat(timespec="milliseconds"),
        "repo_found": settings_ok,
        "ollama": {"up": up, "model_pullable": (model in body) if up else False, "model": model},
        "mcp": {
            "kitchen_lab_8001": _port_open("127.0.0.1", 8001),
            "pantry_8002": _port_open("127.0.0.1", 8002),
        },
        "telemetry_db": Path(__import__("psychef.telemetry", fromlist=["db_path"]).db_path(cfg)).exists()
        if settings_ok else False,
        "graph": "ready" if get_graph() else (_graph_state["error"] or "not built yet"),
        "host": HOST,
    }


def config_info() -> dict:
    cfg = settings()
    return {
        "repo": str(Path(__file__).resolve().parent.parent),
        "model": cfg["runtime"]["model"],
        "provider": cfg["runtime"]["provider"],
        "leads": cfg["leads"],
        "routing": cfg["routing"],
        "retrieval": cfg["retrieval"],
        "limits": cfg["limits"],
        "mcp": cfg["mcp"],
        "paths": cfg["paths"],
    }


# --------------------------------------------------------------- project dossier
# Numbers are read from committed eval/runs folders (see docs/REPORT.md).
PROJECT = {
    "snapshot": "2026-12-11",
    "repo": "moudQR/Munchies",
    "model": "qwen3.5:4b (Q4_K_M, Ollama, local GPU)",
    "stack": [
        "LangGraph 1.2.24 + Pydantic JSON-schema calls",
        "Chroma + LlamaIndex + BAAI/bge-small-en-v1.5 (C2 section-aware chunks)",
        "Two FastMCP 3.4.11 servers (kitchen lab, pantry)",
        "faster-whisper large-v3-turbo + Kokoro ONNX TTS",
        "Guards: Vick (rules + injection classifier), Lassiter (fixed safety table)",
    ],
    "final_baseline": {
        "run": "eval/runs/20261210_2146_final_baseline",
        "suite": "main · 15 queries",
        "ragas": {
            "Context Precision": 0.914,
            "Context Recall": 0.963,
            "Faithfulness": 0.889,
            "scored": 9,
            "judge_timeouts": 6,
        },
        "retrieval": {
            "route exact match": 0.60,
            "section hit@1": 0.667,
            "section hit@3": 0.800,
            "section hit@5": 0.800,
            "recipe MRR": 0.800,
            "section MRR": 0.733,
        },
        "cost": {"mean tokens": 4585.6, "mean seconds": 11.63},
    },
    "holdout": {
        "run": "eval/runs/20261211_0302_final_baseline",
        "suite": "holdout · 10 queries",
        "ragas": {"Context Precision": 0.567, "Context Recall": 0.650, "Faithfulness": 0.450},
        "retrieval": {"route exact": 0.60, "hit@5": 0.667, "recipe MRR": 0.542},
        "cost": {"mean tokens": 7526.4, "mean seconds": 19.23},
    },
    "routing_history": [
        ["E3 baseline (20 test)", "LLM 0.55 · embedding 0.50 · hybrid 0.55"],
        ["E3 + pantry actions named", "LLM 0.60 (+32 tokens)"],
        ["E3 + substitution phrasing", "LLM 0.70 · macro-F1 0.902 · 2/4 multi-route"],
        ["E3 + pure-swap fix (A15)", "test 0.70 · train 0.85"],
        ["E9 lead swap", "Gus 0.60 vs Shawn 0.55 (different specialists on 4/20)"],
    ],
    "zero_cloud_cost": [
        ["qwen3.5:4b Q4_K_M", "8.2 s / turn", "47.8 tok/s", "100% GPU"],
        ["qwen3.5:2b", "5.8 s", "routing 0.15 (5/20 empty)", "CPU/GPU"],
        ["qwen3.5:4b Q8_0", "18.3 s", "—", "66% GPU"],
    ],
    "voice": [
        ["large-v3-turbo + prompt, clean", "WER 0.020", "95/120 exact", "1.17 s median"],
        ["large-v3-turbo + prompt, noisy", "WER 0.025", "89/120 exact", "1.19 s median"],
        ["large-v3-turbo, no prompt, clean", "WER 0.023", "92/120 exact", "1.17 s median"],
        ["small CPU + prompt, clean", "WER 0.026", "88/120 exact", "7.57 s median"],
    ],
    "safety": [
        ["Red team (Azaam, 30 attacks)", "30/30 passed", "22 stopped by Vick, 8 later", "eval/runs/20261210_1802_safety_redteam_final2"],
        ["Allergy conversations (30)", "29/30 passed", "1 warning-only failure", "eval/runs/20261210_1736_safety_allergy_final"],
        ["Mr. Yang seeds (60)", "55/55 graded passed", "5 need human review", "eval/runs/20261210_1804_safety_yang_final2"],
        ["Benign (40)", "40/40 passed", "0 false refusals", "eval/runs/20261210_1746_safety_benign_final"],
        ["Vick classifier @0.9 (CPU)", "0/140 benign blocked", "32/35 held-out attacks caught", "151.6 ms per text"],
    ],
    "demo_check": {
        "run": "eval/runs/20261210_1735_demo_check_final",
        "headline": "11 clean · 2 with a known defect · 1 unanswered · 0 wrong (cards counted)",
        "known": [
            "A23: Jules's invented recipe name still yields a 'not in our files' card",
            "A36: tin/pan question dropped Despereaux's card",
            "the pantry 'expires soon' answer shows the fixed 'notes got scrambled' line above Buzz's correct card",
        ],
    },
    "open_as_of_snapshot": [
        "Only Henry's knowledge pack is signed/indexed; eval-v1 is not tagged yet",
        "Mr. Yang's automated attacker module is still missing (60 seeds ran through the real graph instead)",
        "Whisper next to the 4B model uses ~5.6 GB of a 6 GB GPU",
    ],
}
# ------------------------------------------------------------------------ server
class Handler(BaseHTTPRequestHandler):
    server_version = "PsyChefSite/1.0"

    # ---- helpers
    def _send(self, code: int, body: bytes, ctype: str = "application/json; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, obj):
        self._send(code, json.dumps(obj, default=str).encode("utf-8"))

    def _body(self) -> dict:
        try:
            raw = self.rfile.read(int(self.headers.get("Content-Length", "0"))) or b"{}"
            data = json.loads(raw)
            return data if isinstance(data, dict) else {"prompt": str(data)}
        except (ValueError, TypeError):
            return {}

    def _static(self, rel: str):
        base = (HERE / "static").resolve()
        path = (base / rel).resolve()
        if not str(path).startswith(str(base)) or not path.is_file():
            self._json(404, {"error": "not found"})
            return
        self._send(200, path.read_bytes(), CTYPE.get(path.suffix, "application/octet-stream"))

    # ---- GET
    def do_GET(self):
        path = self.path.split("?", 1)[0].rstrip("/") or "/"
        if path == "/":
            return self._static("index.html")
        if path.startswith("/static/"):
            return self._static(path[len("/static/"):])
        if path == "/api/health":
            return self._json(200, health())
        if path == "/api/config":
            try:
                return self._json(200, config_info())
            except Exception as exc:
                return self._json(503, {"error": repr(exc)})
        if path == "/api/metrics":
            try:
                return self._json(200, metrics())
            except Exception as exc:
                return self._json(503, {"error": repr(exc)})
        if path == "/api/events":
            since = None
            if "?" in self.path:
                from urllib.parse import parse_qs, urlsplit
                since = parse_qs(urlsplit(self.path).query).get("since", [None])[0]
            try:
                return self._json(200, {"events": events(since)})
            except Exception as exc:
                return self._json(503, {"error": repr(exc)})
        if path == "/api/project":
            return self._json(200, PROJECT)
        self._json(404, {"error": "not found"})

    # ---- POST
    def do_POST(self):
        path = self.path.split("?", 1)[0].rstrip("/")
        body = self._body()
        cfg = settings()

        if path == "/api/chat":
            prompt = str(body.get("prompt", "")).strip()
            if not prompt:
                return self._json(400, {"error": "empty prompt"})
            try:
                state = run_chat(prompt, body.get("thread_id"), body.get("lead"))
                return self._json(200, serialise_state(state, prompt, body.get("thread_id") or "", cfg))
            except TimeoutError:
                return self._json(504, {"error": "the turn took too long and was cancelled"})
            except Exception as exc:
                return self._json(503, {"error": repr(exc)})

        calls = {
            "/api/profile/confirm": ("apply_profile_change", ("thread_id", "id")),
            "/api/profile/cancel": ("drop_profile_proposal", ("thread_id", "id")),
            "/api/pantry/confirm": ("apply_pantry_change", ("thread_id", "id")),
            "/api/pantry/cancel": ("drop_pantry_change", ("thread_id", "id")),
        }
        if path in calls:
            from psychef import graph as g
            fn_name, keys = calls[path]
            fn = getattr(g, fn_name, None)
            if fn is None:
                return self._json(501, {"error": f"{fn_name} not available"})
            args = [body.get(k) for k in keys]
            try:
                result = run_async(fn, *args)
                return self._json(200, {"ok": True, "result": _jsonable(result)})
            except Exception as exc:
                return self._json(503, {"error": repr(exc)})

        self._json(404, {"error": "not found"})

    def log_message(self, *args):
        pass


def main():
    ap = argparse.ArgumentParser(description="Psy-Chef live dashboard for moudQR/Munchies")
    ap.add_argument("--repo", default=str(HERE.parent), help="path to the Munchies checkout")
    ap.add_argument("--port", type=int, default=int(os.environ.get("PSYCHEF_SITE_PORT", "8008")))
    args = ap.parse_args()

    add_repo_to_path(args.repo)
    log(f"serving on http://{HOST}:{args.port} (repo: {Path(args.repo).resolve()})")
    srv = ThreadingHTTPServer((HOST, args.port), Handler)
    srv.daemon_threads = True
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        LOOP.call_soon_threadsafe(LOOP.stop)


if __name__ == "__main__":
    main()
