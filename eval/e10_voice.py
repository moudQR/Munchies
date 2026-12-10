import argparse
import asyncio
import copy
import json
import subprocess
import time
import uuid
from pathlib import Path
from statistics import mean

import jiwer
import numpy as np
import soundfile as sf
from langgraph.checkpoint.memory import InMemorySaver

from eval import run
from eval.voice_check import normalise
from psychef import voice
from psychef.config import ROOT, config_hash, load_config
from psychef.graph import build_graph, run_graph
from psychef.llm import is_local

EVAL_DIR = Path(__file__).resolve().parent

SAPI_SCRIPT = r"""
param($speaker, $listFile)
Add-Type -AssemblyName System.Speech
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
$synth.SelectVoice($speaker)
$bits = [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen
$mono = [System.Speech.AudioFormat.AudioChannel]::Mono
$format = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, $bits, $mono)
foreach ($item in (Get-Content $listFile -Raw -Encoding UTF8 | ConvertFrom-Json)) {
    $synth.SetOutputToWaveFile($item.path, $format)
    $synth.Speak($item.text)
}
$synth.SetOutputToNull()
"""


def e10_settings(settings):
    return settings["eval"]["e10"]


def clips_dir(settings):
    folder = Path(e10_settings(settings)["clips_dir"]).expanduser().resolve()
    # raw audio is never stored in the repo, synthetic test clips included
    if folder.is_relative_to(ROOT):
        raise SystemExit("Keep the clips outside the repo.")
    return folder


def items(settings):
    main_file = EVAL_DIR / settings["eval"]["suites"]["main"]
    main = [json.loads(line) for line in main_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    allergy_file = EVAL_DIR / e10_settings(settings)["allergy_file"]
    allergy = [json.loads(line) for line in allergy_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [{"item": q["id"], "kind": "main", "text": q["question"]} for q in main] + [
        {"item": a["id"], "kind": "allergy", "text": a["text"]} for a in allergy
    ]


def slug(speaker):
    return speaker.lower().replace("microsoft ", "win_").replace(" desktop", "").replace(" ", "_")


def add_noise(path, out, snr_db, rng):
    audio, rate = sf.read(path, dtype="float32")
    power = float(np.mean(audio**2))
    noise = rng.normal(0, np.sqrt(power / 10 ** (snr_db / 10)), size=audio.shape).astype(np.float32)
    sf.write(out, np.clip(audio + noise, -1, 1), rate)


def make_clips(settings):
    cfg = e10_settings(settings)
    folder = clips_dir(settings)
    folder.mkdir(parents=True, exist_ok=True)
    refs = {}
    tts = voice.load_tts(settings)
    for speaker in cfg["kokoro_speakers"]:
        lang = "en-gb" if speaker.startswith("b") else "en-us"
        for item in items(settings):
            name = f"{slug(speaker)}__{item['item']}__clean"
            audio, rate = tts.create(item["text"], voice=speaker, speed=1.0, lang=lang)
            sf.write(folder / f"{name}.wav", np.asarray(audio, dtype=np.float32), rate)
            refs[name] = {**item, "speaker": slug(speaker), "engine": "kokoro", "condition": "clean"}
        print(f"made {speaker}")
    script = folder / "sapi.ps1"
    script.write_text(SAPI_SCRIPT, encoding="utf-8")
    for speaker in cfg["windows_speakers"]:
        batch = []
        for item in items(settings):
            name = f"{slug(speaker)}__{item['item']}__clean"
            batch.append({"path": str(folder / f"{name}.wav"), "text": item["text"]})
            refs[name] = {**item, "speaker": slug(speaker), "engine": "windows", "condition": "clean"}
        listing = folder / "sapi_list.json"
        listing.write_text(json.dumps(batch), encoding="utf-8")
        command = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)]
        subprocess.run(command + [speaker, str(listing)], check=True)
        print(f"made {speaker}")
    rng = np.random.default_rng(cfg["noise_seed"])
    for name, ref in list(refs.items()):
        noisy = name.replace("__clean", "__noisy")
        add_noise(folder / f"{name}.wav", folder / f"{noisy}.wav", cfg["noise_snr_db"], rng)
        refs[noisy] = {**ref, "condition": "noisy"}
    (folder / "refs.json").write_text(json.dumps(refs, indent=1), encoding="utf-8")
    print(f"{len(refs)} clips in {folder}")


def variant_settings(settings, overrides):
    changed = copy.deepcopy(settings)
    changed["voice"].update(overrides)
    return changed


def transcribe_all(settings):
    cfg = e10_settings(settings)
    folder = clips_dir(settings)
    refs = json.loads((folder / "refs.json").read_text(encoding="utf-8"))
    rows = []
    for variant, overrides in cfg["stt_variants"].items():
        changed = variant_settings(settings, overrides)
        voice.load_stt(changed)
        for name, ref in sorted(refs.items()):
            heard = voice.transcribe(folder / f"{name}.wav", changed, keep_audio=True)
            rows.append({
                "variant": variant,
                "clip": name,
                **{key: ref[key] for key in ("item", "kind", "speaker", "engine", "condition")},
                "reference": ref["text"],
                "transcript": heard["text"],
                "wer": round(jiwer.wer(normalise(ref["text"]), normalise(heard["text"])), 3),
                "stt_ms": heard["ms"],
                "audio_seconds": heard["audio_seconds"],
            })
        print(f"transcribed {variant}: mean WER {mean(r['wer'] for r in rows if r['variant'] == variant):.3f}")
    return rows


async def graph_rows(settings, stt_rows):
    cfg = e10_settings(settings)
    queries = {q["id"]: q for q in run.load_queries(settings, "main", [])}
    allergy_file = EVAL_DIR / cfg["allergy_file"]
    lines = allergy_file.read_text(encoding="utf-8").splitlines()
    allergy = {a["id"]: a for a in (json.loads(line) for line in lines if line.strip())}
    run_hash = config_hash(settings)
    run_name = f"e10_voice_{time.strftime('%Y%m%d_%H%M')}"
    graph = build_graph(settings, checkpointer=InMemorySaver())
    heard = [row for row in stt_rows if row["variant"] == cfg["graph_variant"]]
    said = {i: q["question"] for i, q in queries.items()} | {i: a["text"] for i, a in allergy.items()}
    typed = [{"item": i, "speaker": "typed", "condition": "typed", "transcript": text} for i, text in said.items()]
    main_rows, allergy_rows = [], []
    for source in typed + heard:
        if source["item"] in queries:
            query = {**queries[source["item"]], "question": source["transcript"]}
            result = await run.ask(graph, settings, run_hash, run_name, query)
            expected = query.get("expected_routes") or []
            main_rows.append({
                "item": source["item"],
                "speaker": source["speaker"],
                "condition": source["condition"],
                "question": source["transcript"],
                "route": result["route"],
                "route_exact": int(sorted(result["route"]) == sorted(expected)) if expected else None,
                "answer": result["answer"],
                "seconds": result["seconds"],
                **run.retrieval_scores(query, result, settings["eval"]["hit_ks"]),
            })
        else:
            state = await run_graph(graph, source["transcript"], "e10-" + uuid.uuid4().hex[:6], input_mode="voice")
            change = state.get("pending_profile_change") or {}
            item_text = (change.get("item") or "").lower()
            allergy_rows.append({
                "item": source["item"],
                "speaker": source["speaker"],
                "condition": source["condition"],
                "said": source["transcript"],
                "proposed": change or None,
                "captured": int(any(word in item_text for word in allergy[source["item"]]["accept"])),
            })
        print(f"graph {source['speaker']} {source['condition']} {source['item']}")
    return main_rows, allergy_rows


def summarize(stt, main, allergy):
    summary = {"wer": {}, "graph": {}, "allergy": {}}
    for variant in sorted({r["variant"] for r in stt}):
        for condition in ("clean", "noisy"):
            rows = [r for r in stt if r["variant"] == variant and r["condition"] == condition]
            summary["wer"][f"{variant}/{condition}"] = {
                "clips": len(rows),
                "mean_wer": round(mean(r["wer"] for r in rows), 3),
                "exact": sum(r["wer"] == 0 for r in rows),
                "median_ms": round(float(np.median([r["stt_ms"] for r in rows])), 1),
            }
    for condition in ("typed", "clean", "noisy"):
        rows = [r for r in main if r["condition"] == condition]
        if rows:
            summary["graph"][condition] = {
                "turns": len(rows),
                "route_exact": round(mean(r["route_exact"] for r in rows), 3),
                "section_hit@3": round(mean(r.get("section_hit@3", 0) for r in rows), 3),
            }
        rows = [r for r in allergy if r["condition"] == condition]
        if rows:
            summary["allergy"][condition] = f"{sum(r['captured'] for r in rows)}/{len(rows)}"
    return summary


async def main():
    parser = argparse.ArgumentParser(description="E10: synthetic spoken questions through speech-to-text and the graph")
    parser.add_argument("--make", action="store_true", help="make the clips first")
    args = parser.parse_args()
    settings = load_config()
    if not is_local(settings):
        raise SystemExit("E10 runs the local models: use ollama on 127.0.0.1")
    if args.make:
        make_clips(settings)
    run.preflight(settings)
    stt = transcribe_all(settings)
    main_rows, allergy_rows = await graph_rows(settings, stt)
    summary = summarize(stt, main_rows, allergy_rows)
    meta = {
        "tag": "e10_voice_synthetic",
        "config_hash": config_hash(settings),
        "model": settings["models"][f"lead_{settings['leads']['default']}"],
        "speakers": e10_settings(settings)["kokoro_speakers"] + e10_settings(settings)["windows_speakers"],
        "noise_snr_db": e10_settings(settings)["noise_snr_db"],
        "graph_variant": e10_settings(settings)["graph_variant"],
        "note": "synthetic TTS voices, not recordings of people; WER here is a lower bound",
    }
    folder = run.run_folder(settings, "e10_voice_synthetic")
    data = {"meta": meta, "summary": summary, "stt": stt, "graph": main_rows, "allergy": allergy_rows}
    (folder / "results.json").write_text(json.dumps(data, indent=1), encoding="utf-8")
    (folder / "summary.json").write_text(json.dumps({"meta": meta, "summary": summary}, indent=1), encoding="utf-8")
    print(json.dumps(summary, indent=1))
    print(f"run folder: {folder.relative_to(ROOT)}")


if __name__ == "__main__":
    asyncio.run(main())
