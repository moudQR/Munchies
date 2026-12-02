import hashlib
import os
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf

from psychef.config import ROOT, load_config

_stt_models = {}
_tts_pipelines = {}


class VoiceTooLong(Exception):
    pass


def vocabulary_prompt(config):
    if not config["voice"]["stt_vocabulary_prompt"]:
        return None
    path = ROOT / config["voice"]["stt_vocabulary_file"]
    if not path.exists():
        return None
    lines = [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return ", ".join(lines) + "."


def add_cuda_dlls():
    if os.name != "nt":
        return
    # On Windows, cuBLAS 12 and cuDNN 9 come from the nvidia-*-cu12 wheels; put their bin folders on the search path.
    for package in ("cublas", "cudnn"):
        folder = Path(sys.prefix) / "Lib" / "site-packages" / "nvidia" / package / "bin"
        if folder.exists():
            os.add_dll_directory(str(folder))
            os.environ["PATH"] = str(folder) + os.pathsep + os.environ["PATH"]


def load_stt(config):
    voice = config["voice"]
    key = (voice["stt_model"], voice["stt_device"], voice["stt_compute_type"])
    if key not in _stt_models:
        from faster_whisper import WhisperModel

        if voice["stt_device"] == "cuda":
            add_cuda_dlls()

        _stt_models[key] = WhisperModel(
            voice["stt_model"], device=voice["stt_device"], compute_type=voice["stt_compute_type"]
        )
    return _stt_models[key]


def transcribe(audio_path, config=None, keep_audio=False):
    config = config or load_config()
    voice = config["voice"]
    started = time.perf_counter()
    try:
        model = load_stt(config)
        segments, info = model.transcribe(
            str(audio_path),
            language=voice["stt_language"],
            initial_prompt=vocabulary_prompt(config),
            vad_filter=voice["vad_filter"],
            beam_size=voice["stt_beam_size"],
        )
        if info.duration > voice["max_voice_seconds"]:
            raise VoiceTooLong(f"Voice notes can be at most {voice['max_voice_seconds']} seconds.")
        text = " ".join(segment.text.strip() for segment in segments).strip()
    finally:
        # Raw audio is never stored: delete it as soon as we have the transcript.
        if not keep_audio:
            Path(audio_path).unlink(missing_ok=True)
    ms = (time.perf_counter() - started) * 1000
    return {
        "text": text,
        "direction": "stt",
        "model": voice["stt_model"],
        "audio_seconds": round(info.duration, 2),
        "ms": round(ms, 1),
        "real_time_factor": round(ms / 1000 / info.duration, 3) if info.duration else None,
        "chars": len(text),
    }


def voice_for(persona, config):
    voices = config["voice"]["tts_voices"]
    return voices.get(persona, voices["shawn"])


def load_tts(lang_code, config):
    if lang_code not in _tts_pipelines:
        from kokoro import KPipeline

        _tts_pipelines[lang_code] = KPipeline(
            lang_code=lang_code, repo_id="hexgrad/Kokoro-82M", device=config["voice"]["tts_device"]
        )
    return _tts_pipelines[lang_code]


def speak(text, persona="shawn", config=None):
    config = config or load_config()
    voice_name = voice_for(persona, config)
    started = time.perf_counter()
    pipeline = load_tts(voice_name[0], config)
    pieces = [np.asarray(audio) for _, _, audio in pipeline(text, voice=voice_name, speed=config["voice"]["tts_speed"])]
    audio = np.concatenate(pieces) if pieces else np.zeros(0, dtype=np.float32)
    rate = config["voice"]["tts_sample_rate"]
    ms = (time.perf_counter() - started) * 1000
    seconds = len(audio) / rate
    stats = {
        "direction": "tts",
        "model": voice_name,
        "audio_seconds": round(seconds, 2),
        "ms": round(ms, 1),
        "real_time_factor": round(ms / 1000 / seconds, 3) if seconds else None,
        "chars": len(text),
    }
    return (rate, audio), stats


def speak_cached(text, persona, config=None):
    config = config or load_config()
    cache_dir = ROOT / config["paths"]["tts_cache"]
    cache_dir.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256(f"{voice_for(persona, config)}|{text}".encode()).hexdigest()[:16]
    path = cache_dir / f"{key}.wav"
    if not path.exists():
        (rate, audio), _ = speak(text, persona, config)
        sf.write(path, audio, rate)
    return str(path)
