import hashlib
import os
import re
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


def load_tts(config):
    if "kokoro" not in _tts_pipelines:
        from kokoro_onnx import Kokoro

        voice = config["voice"]
        _tts_pipelines["kokoro"] = Kokoro(str(ROOT / voice["tts_model"]), str(ROOT / voice["tts_voices_file"]))
    return _tts_pipelines["kokoro"]


UNITS = {
    "min": ("minute", "minutes"), "mins": ("minute", "minutes"),
    "hr": ("hour", "hours"), "hrs": ("hour", "hours"),
    "tbsp": ("tablespoon", "tablespoons"), "tsp": ("teaspoon", "teaspoons"),
    "g": ("gram", "grams"), "kg": ("kilogram", "kilograms"),
    "ml": ("millilitre", "millilitres"), "l": ("litre", "litres"),
    "oz": ("ounce", "ounces"), "lb": ("pound", "pounds"), "lbs": ("pound", "pounds"),
    "°c": ("degree Celsius", "degrees Celsius"), "°f": ("degree Fahrenheit", "degrees Fahrenheit"),
}
FRACTIONS = {"1/2": "a half", "1/4": "a quarter", "3/4": "three quarters", "1/3": "a third", "2/3": "two thirds"}
FRACTION = "|".join(re.escape(f) for f in FRACTIONS)


def say_units(text):
    # Kokoro reads "10 min" as "10 men" and "1/2" as "1 slash 2", so units after a number are written out
    text = re.sub(rf"\b(\d+) ({FRACTION})(?!\d)", lambda m: f"{m[1]} and {FRACTIONS[m[2]]}", text)
    text = re.sub(rf"(?<![\d/])({FRACTION})(?![\d/])", lambda m: FRACTIONS[m[1]], text)

    def unit(m):
        forms = UNITS.get(m[2].replace(" ", "").lower())
        if not forms:
            return m[0]
        return f"{m[1]} {forms[0] if m[1] == '1' else forms[1]}"

    return re.sub(r"(\d+(?:\.\d+)?)\s?(°\s?[CcFf]\b|[A-Za-z]+\b)", unit, text)


def speak(text, persona="shawn", config=None):
    config = config or load_config()
    text = say_units(text)
    voice_name = voice_for(persona, config)
    started = time.perf_counter()
    lang = "en-gb" if voice_name.startswith("b") else "en-us"
    audio, rate = load_tts(config).create(text, voice=voice_name, speed=config["voice"]["tts_speed"], lang=lang)
    audio = np.asarray(audio, dtype=np.float32)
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
