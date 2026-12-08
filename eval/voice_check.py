import argparse
import asyncio
import json
import os
import time
import uuid
from pathlib import Path

import jiwer
from langgraph.checkpoint.memory import InMemorySaver

from psychef import voice
from psychef.config import ROOT, config_hash, load_config
from psychef.graph import build_graph, run_graph
from psychef.llm import is_local
from psychef.telemetry import vram_used_mb

OFFLINE_VARS = ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE")
PROXY_VARS = ("HTTP_PROXY", "HTTPS_PROXY")


def normalise(text):
    return " ".join("".join(c if c.isalnum() or c == "'" else " " for c in text.lower()).split())


async def ask(graph, settings, wav, reference):
    heard = voice.transcribe(wav, settings, keep_audio=True)
    start = time.perf_counter()
    state = await run_graph(graph, heard["text"], "voice-" + uuid.uuid4().hex[:6], input_mode="voice")
    return {
        "clip": wav.name,
        "reference": reference,
        "transcript": heard["text"],
        "wer": round(jiwer.wer(normalise(reference), normalise(heard["text"])), 3),
        "audio_seconds": heard["audio_seconds"],
        "stt_ms": heard["ms"],
        "graph_seconds": round(time.perf_counter() - start, 1),
        "input_mode": state.get("input_mode"),
        # "Gus, take over" in a clip switches the lead, so each row says who answered
        "lead": state.get("lead"),
        "model": settings["models"].get(f"lead_{state.get('lead')}"),
        "route": (state.get("case") or {}).get("specialists"),
        "answer": (state.get("answer") or {}).get("answer"),
        "pending_profile_change": state.get("pending_profile_change"),
    }


def markdown(rows, meta):
    lines = [f"# {meta['label']}", "", json.dumps(meta), "", "| transcript | WER | stt ms | route | answer |"]
    lines.append("|---|---|---|---|---|")
    for row in rows:
        answer = (row["answer"] or "").replace("\n", " ").replace("|", "/")
        route = ", ".join(row["route"] or []) or "-"
        lines.append(f"| {row['transcript']} | {row['wer']} | {row['stt_ms']} | {route} | {answer} |")
    return "\n".join(lines) + "\n"


async def main():
    settings = load_config()
    parser = argparse.ArgumentParser(description="Spoken questions through faster-whisper and the real graph.")
    parser.add_argument("audio", type=Path, help="folder with <name>.wav clips and refs.json {name: what was said}")
    parser.add_argument("--label", default="voice_check")
    args = parser.parse_args()
    if not is_local(settings):
        raise SystemExit("The voice check runs the local models: use ollama on 127.0.0.1 in config.local.yaml")
    audio = args.audio.resolve()
    # raw audio is never stored in the repo, test clips included
    if audio.is_relative_to(ROOT):
        raise SystemExit("Keep the clips outside the repo.")
    refs = json.loads((audio / "refs.json").read_text(encoding="utf-8-sig"))
    clips = {name: (audio / f"{name}.wav").resolve() for name in sorted(refs)}
    if any(clip.parent != audio for clip in clips.values()):
        raise SystemExit("Every clip must sit in the audio folder itself, not behind a link or a path.")
    graph = build_graph(settings, checkpointer=InMemorySaver())
    await run_graph(graph, "hi", "warm-" + uuid.uuid4().hex[:6])
    # with the model on our GPU server this GPU holds Whisper only, so no LLM or combined reading (Codex, 8 Dec)
    remote = settings["runtime"]["model_server"]
    vram_llm = None if remote else vram_used_mb()
    voice.load_stt(settings)
    vram_laptop = vram_used_mb()
    rows = [await ask(graph, settings, clip, refs[name]) for name, clip in clips.items()]
    meta = {
        "label": args.label,
        "config_hash": config_hash(settings),
        "model_server": settings["runtime"]["model_server"],
        "default_lead": settings["leads"]["default"],
        "default_model": settings["models"][f"lead_{settings['leads']['default']}"],
        "stt": {key: settings["voice"][key] for key in ("stt_model", "stt_device", "stt_compute_type")},
        "offline": {name: os.environ.get(name) for name in OFFLINE_VARS},
        # a proxy URL can hold a password, so only whether one is set
        "proxy_set": {name: bool(os.environ.get(name)) for name in PROXY_VARS},
        "vram_llm_mb": vram_llm,
        "vram_llm_and_stt_mb": None if remote else vram_laptop,
        "vram_laptop_stt_only_mb": vram_laptop if remote else None,
    }
    run = ROOT / settings["paths"]["eval_runs"] / f"{time.strftime('%Y%m%d_%H%M')}_{args.label}"
    base, number = run, 1
    while run.exists():
        number += 1
        run = base.with_name(f"{base.name}_{number}")
    run.mkdir(parents=True)
    (run / "results.json").write_text(json.dumps({"meta": meta, "rows": rows}, indent=2), encoding="utf-8")
    (run / "summary.md").write_text(markdown(rows, meta), encoding="utf-8")
    print(markdown(rows, meta))
    print(f"run folder: {run.relative_to(ROOT)}")


if __name__ == "__main__":
    asyncio.run(main())
