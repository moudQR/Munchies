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
| Kokoro on CPU, warm | torch package: 12–18 s per sentence; **kokoro-onnx int8: ~2 s for 7–8 s of audio** (see below) |
| Kokoro first call | torch package downloaded its model and spaCy once (85–110 s); kokoro-onnx loads the local files |

## What everyone needs to do on Windows

1. **CUDA DLLs**: `pip install -r requirements.txt` now pulls `nvidia-cublas-cu12` and `nvidia-cudnn-cu12` (Windows wheels exist; AGENT_SPEC §6 said the pip route was Linux-only, that's out of date). `voice.add_cuda_dlls()` adds their `bin` folders to the DLL search path, so **no PATH editing**. Without them: `RuntimeError: Library cublas64_12.dll is not found or cannot be loaded`.
2. **eSpeak NG** for Kokoro: `winget install eSpeak-NG.eSpeak-NG` (goes to `C:\Program Files\eSpeak NG\`).
3. Download the two Kokoro model files (below) before the first run.
4. The "symlinks on Windows" warning from Hugging Face is harmless (it copies instead of linking).

## Problem found and fixed: Kokoro (torch) was too slow on CPU

With the `kokoro` 0.9.4 package (torch, CPU) one sentence took 12–18 s (cProfile: ~70% in `torch.conv1d` in the vocoder; not threads, denormals, oneDNN or OneDrive). **Fix (4 Dec): `kokoro-onnx` 0.6.1 with the int8 model**, same Kokoro voices: ~2 s for 7–8 s of audio (am_puck 2.3 s, am_michael 2.5 s, bm_george 2.3 s, am_onyx 1.9 s), about 4x faster than real time. Small download (~120 MB), no GPU needed. `requirements.txt` now has `kokoro-onnx` instead of `kokoro`.

**Everyone downloads the two model files once** (gitignored, ~120 MB):
```
mkdir storage\kokoro
curl -L -o storage/kokoro/kokoro-v1.0.int8.onnx https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.int8.onnx
curl -L -o storage/kokoro/voices-v1.0.bin https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin
```

If your repo is in OneDrive, keep the **venv outside it** (e.g. `py -3.11 -m venv C:\dev\Munchies\.venv`, then `pip install -r requirements.txt -e <repo>`), so OneDrive doesn't sync several GB of packages.

## Still open

- VRAM with `qwen3.5:4b` and whisper loaded together (needs S1's numbers from Aarya; 3.3 GB model + ~1.5 GB context + 1.1 GB whisper should fit in 6 GB, to be measured).
- `small` on CPU for teammates without a GPU: not measured yet.
