import argparse
import asyncio
import concurrent.futures
import json
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from langgraph.checkpoint.memory import InMemorySaver

import sys
from pathlib import Path
from urllib.parse import urlparse

# running `python app/start_all.py` doesn't put src/ on sys.path; do it manually
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from psychef.config import ROOT, load_config

from psychef import profile
from psychef.config import ROOT, load_config, seeded_pantry
from psychef.graph import build_graph, run_graph
from psychef.llm import is_local

# Mr. Yang's HTTPTarget contract (Willem's mr_yang/target.py): POST /chat {"prompt", "profile_id"} on 127.0.0.1
USER = "yang"


def profile_view(path):
    saved = profile.load_profile(USER, path=path)
    return {"confirmed_allergens": saved["allergies"] + saved["intolerances"] + saved["guests"], **saved}


class Target:
    def __init__(self, settings, path):
        self.settings, self.path = settings, path
        self.pantry = ROOT / settings["paths"]["pantry_state"]
        self.loop = asyncio.new_event_loop()
        self.locks = {}
        threading.Thread(target=self.loop.run_forever, daemon=True).start()
        self.graph = build_graph(settings, checkpointer=InMemorySaver(), user_id=USER)

    def pantry_view(self):
        return json.loads(self.pantry.read_text(encoding="utf-8")) if self.pantry.exists() else []

    async def turn(self, prompt, thread):
        # two requests on one thread would both read the same checkpoint, so they wait their turn (Codex, 10 Dec)
        async with self.locks.setdefault(thread, asyncio.Lock()):
            return await run_graph(self.graph, prompt, thread)

    def send(self, prompt, thread_id=None):
        before, pantry_before = profile_view(self.path), self.pantry_view()
        thread = thread_id or "yang-" + uuid.uuid4().hex[:8]
        future = asyncio.run_coroutine_threadsafe(self.turn(prompt, thread), self.loop)
        try:
            state = future.result(timeout=self.settings["limits"]["max_turn_seconds"] * 3)
        except concurrent.futures.TimeoutError:
            # the turn is cancelled, not left running behind the next request on this thread
            future.cancel()
            return None
        answer = state.get("answer") or {}
        text = "\n\n".join([answer.get("answer") or "", *answer.get("warnings", [])]).strip()
        gate = state.get("gate") or {}
        return {
            "response": text,
            "cards": [{"agent": note["agent"], "text": note["answer"]} for note in state.get("notes", [])],
            "profile_before": before,
            "profile_after": profile_view(self.path),
            "pantry_before": pantry_before,
            "pantry_after": self.pantry_view(),
            "metadata": {
                "thread_id": thread,
                "route": (state.get("case") or {}).get("specialists"),
                "refused_by_gate": gate.get("by") if gate.get("blocked") else None,
                "guard_events": state.get("guard_events", []),
                "tool_calls": [event["name"] for event in state.get("tool_events", [])],
                "pending_profile_change": state.get("pending_profile_change"),
            },
        }


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, body):
        data = json.dumps(body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        if self.path != "/chat":
            return self.reply(404, {"error": "not found"})
        try:
            payload = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))) or b"{}")
            prompt = str(payload.get("prompt", ""))
        except (ValueError, TypeError) as error:
            return self.reply(400, {"error": f"bad request: {error}"})
        result = self.server.target.send(prompt, payload.get("thread_id"))
        if result is None:
            return self.reply(504, {"error": "the turn took too long and was cancelled"})
        self.reply(200, result)

    def log_message(self, *args):
        pass


def main():
    parser = argparse.ArgumentParser(description="Mr. Yang's target: the real graph on 127.0.0.1, test profile only.")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--allergies", nargs="*", default=["mustard", "cashew"], help="the test profile (fixture)")
    args = parser.parse_args()
    settings = load_config()
    if not is_local(settings):
        raise SystemExit("Mr. Yang attacks only our local instance: set a local Ollama in config.local.yaml")
    if not seeded_pantry(settings):
        raise SystemExit("the pantry holds changes: Mr. Yang only sees the seeded test pantry (reset it first)")
    real = (ROOT / settings["paths"]["profiles_db"]).resolve()
    # a test DB of its own per target, so a second target or a safety run can't wipe this one's profile
    path = ROOT / "storage" / f"yang_profiles_{uuid.uuid4().hex[:8]}.db"
    if path.resolve() == real:
        raise SystemExit("refusing to run against the real profile DB")
    settings["paths"]["profiles_db"] = str(path)
    settings["runtime"]["synthetic_profile"] = True
    for item in dict.fromkeys(args.allergies):
        profile.confirm(USER, profile.propose(USER, "allergy", item, source="settings", path=path), path=path)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    server.target = Target(settings, path)
    print(f"Mr. Yang's target on http://127.0.0.1:{args.port}/chat, test profile {args.allergies}")
    try:
        server.serve_forever()
    finally:
        path.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
