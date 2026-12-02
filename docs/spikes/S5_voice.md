# Spike S5: voice in and out on Windows (Azaam, 30 Nov 2026)

Machine: RTX 3050 6 GB laptop GPU, Windows 11, Python 3.11.9, faster-whisper 1.2.1 (CTranslate2 4.9.1), kokoro 0.9.4, torch 2.15.0+cpu, eSpeak NG 1.52.0. Script: Kokoro speaks a test line → WAV → `psychef.voice.transcribe` on the GPU.

## Result: passes

| Check | Result |
|---|---|
| faster-whisper `large-v3-turbo`, `int8_float16`, CUDA | works after the DLL fix below |
| Transcript of the test line (Kokoro `am_michael`) | word-perfect: "I caught two mackerel this morning, and my wife is allergic to mustard. Can I grill them tonight with tahini and speculoos?" |
| STT time, 8.6 s note | first call 12.8 s (model load), warm 0.7 s (real-time factor 0.08) |
| VRAM for the STT model | ~1.1 GB (368 → 1512 MB used, nvidia-ml-py) |
| Raw audio deleted after transcription | yes |
| Kokoro on CPU, warm | 1.5 s for 5.9 s of audio once; 12–18 s in later runs (see below) |
| Kokoro first call | 85–110 s: downloads the model, the voices and spaCy `en_core_web_sm` once |

## What everyone needs to do on Windows

1. **CUDA DLLs**: `pip install -r requirements.txt` now pulls `nvidia-cublas-cu12` and `nvidia-cudnn-cu12` (Windows wheels exist; AGENT_SPEC §6 said the pip route was Linux-only, that's out of date). `voice.add_cuda_dlls()` adds their `bin` folders to the DLL search path, so **no PATH editing**. Without them: `RuntimeError: Library cublas64_12.dll is not found or cannot be loaded`.
2. **eSpeak NG** for Kokoro: `winget install eSpeak-NG.eSpeak-NG` (goes to `C:\Program Files\eSpeak NG\`).
3. Run Kokoro once before a demo, so the downloads are cached in `~/.cache/huggingface`.
4. The "symlinks on Windows" warning from Hugging Face is harmless (it copies instead of linking).

## Problem found: Kokoro speed on CPU is unstable

The same sentence took 1.5 s in one run and 12–18 s in later runs (5.9–7.8 s of audio). cProfile: ~70% of the time is `torch.conv1d` in Kokoro's vocoder (`istftnet.py`). Not the cause: thread count (4/6/10), denormals (`set_flush_denormal`), oneDNN on/off (off is slower), OneDrive syncing (moving the repo to `C:\dev\Munchies` didn't help). A plain matmul benchmark is fast, so it's specific to these convolutions on this CPU. Options: Kokoro on the GPU (CUDA torch, VRAM is tight next to qwen3.5:4b + whisper), `kokoro-onnx` on CPU, or Piper (backup in AGENT_SPEC §6). To decide before Tue 1 Dec.

If your repo is in OneDrive, keep the **venv outside it** (e.g. `py -3.11 -m venv C:\dev\Munchies\.venv`, then `pip install -r requirements.txt -e <repo>`), so OneDrive doesn't sync several GB of packages.

## Still open

- VRAM with `qwen3.5:4b` and whisper loaded together (needs S1's numbers from Aarya; 3.3 GB model + ~1.5 GB context + 1.1 GB whisper should fit in 6 GB, to be measured).
- `small` on CPU for teammates without a GPU: not measured yet.
