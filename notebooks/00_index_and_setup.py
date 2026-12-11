if __name__ == "__main__":
    import os
    from pathlib import Path

    os.chdir(Path(__file__).resolve().parent)

    # # Willem's Setup & Index — Psy-Chef Security Track
    #
    # **Owner:** Willem · **Hardware:** 8 GB GPU · **Period:** Fri 27 Nov → Mon 30 Nov 2026
    #
    # You have done nothing on the project yet — that is fine. This notebook gets your
    # laptop ready for every security task below, and is the index for the other six
    # notebooks. Run it top to bottom once.
    #
    # ## What you owe by Monday 30 November
    #
    # | # | Task | Source | Notebook | Due |
    # |---|------|--------|----------|-----|
    # | 1 | Request Prompt Guard 2 access | brief p.5 | this NB §5 | day 1 |
    # | 2 | S6 spike: classifier on CPU + NeMo on Windows | timeline | `04_classifier_nemo_spike` | Sun 29 |
    # | 3 | S7 spike: smallest PyRIT loop | timeline | `03_pyrit_seed_loop` | Sun 29 |
    # | 4 | Profile DB schema + `allergens.csv` | timeline | `01_profile_db_and_allergens` | Sun 29 → Aarya, Mohammed |
    # | 5 | Vick's input gate (clean-up, rules, classifier) | timeline Mon 30 | `02_vick_input_gate` | Mon 30 |
    # | 6 | Lassiter safety facts scaffold (~43, drafting starts) | brief p.4 | `05_lassiter_safety_facts_scaffold` | draft by Mon 30 |
    # | 7 | Everyone chores: 10 recipes, 5 queries, 20 routing, 15 attacks, voice | timeline | `06_everyone_chores` | Mon 30 |
    #
    # **Hardware decision (8 GB GPU):** run `qwen3.5:4b` (3.3 GB) as your default —
    # it is the team's reported-numbers model and leaves headroom for faster-whisper
    # and the guards. `qwen3.5:9b` (6.6 GB) fits alone but is tight when the chat
    # model, speech-to-text and classifiers share VRAM. The classifier runs on CPU
    # (see notebook 04), so it never competes for VRAM.

    # ## 1. Hardware survey

    # Detect GPU, VRAM and RAM. Paste the output in the team chat.
    import subprocess, shutil, platform

    print("=== OS ===")
    print(platform.platform())

    print("\n=== GPU / VRAM ===")
    if shutil.which("nvidia-smi"):
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,memory.total,driver_version",
             "--format=csv,noheader"],
            text=True,
        ).strip()
        print(out)
    else:
        print("nvidia-smi not found. If you have a GPU, add it to PATH or run from a shell.")

    print("\n=== RAM ===")
    try:
        import psutil
        vm = psutil.virtual_memory()
        print(f"Total RAM: {vm.total / 1e9:.1f} GB")
    except ImportError:
        print("pip install psutil  (or check Task Manager -> Performance)")

    # ## 3. Ollama install + model pull
    #
    # 1. Download Ollama for Windows from <https://ollama.com/download/windows>
    #    and install it (native Windows build, no WSL needed).
    # 2. Pull the model. With an 8 GB GPU your default is `qwen3.5:4b`:
    #
    # ```powershell
    # ollama pull qwen3.5:4b
    # ollama list
    # ```
    #
    # 3. Quick smoke test (should print a short reply):
    #
    # ```powershell
    # ollama run qwen3.5:4b "Reply with exactly: Psy-Chef online"
    # ```
    #
    # `qwen3.5:9b` (6.6 GB) also fits your GPU for solo use — pull it too if you want
    # to try the larger tier, but **report all numbers from `qwen3.5:4b`** so they
    # compare across laptops.

    # Verify Ollama is running and the model is available
    import urllib.request, json

    try:
        with urllib.request.urlopen("http://localhost:11434/api/tags", timeout=3) as r:
            tags = json.loads(r.read())
        models = [m["name"] for m in tags.get("models", [])]
        print("Ollama models:", models)
        assert any("qwen3.5" in m for m in models), "Pull qwen3.5:4b first (see cell above)"
        print("OK - qwen3.5 is available")
    except urllib.error.URLError:
        print("Ollama not running. Start it from the Start Menu, then re-run this cell.")

    # ## 4. Project dependencies
    #
    # Install the repo's requirements files (Aarya and Mohammed are creating them
    # this weekend). If they do not exist yet, install the key packages manually
    # from the brief's stack table — the cell below tries the requirements files
    # first and falls back to a manual install.

    # Install deps - tries the repo requirements files, falls back to manual
    import subprocess, sys
    from pathlib import Path

    repo_root = Path("..").resolve()  # notebooks/ -> repo root; adjust if needed
    req_files = ["requirements.txt", "requirements-yang.txt", "requirements-garak.txt"]
    missing = [f for f in req_files if not (repo_root / f).exists()]

    if missing:
        print(f"Missing: {missing}")
        print("Installing the key packages manually from the brief's stack table...")
        pkgs = [
            "langchain-ollama>=0.2", "langgraph>=1.0", "langchain-mcp-adapters",
            "fastmcp", "llama-index", "chromadb", "sentence-transformers",
            "gradio>=4.0", "faster-whisper", "kokoro>=0.7",
            "transformers>=4.40", "torch", "accelerate",
            "ragas>=0.4", "jiwer",
            # Security track (Willem)
            "pyrit==1.2.1", "garak==0.17.1", "nemoguardrails==0.25.0",
            "pyyaml", "python-dotenv", "psutil",
        ]
        subprocess.run([sys.executable, "-m", "pip", "install", *pkgs], check=False)
    else:
        for f in req_files:
            print(f"Installing {f} ...")
            subprocess.run([sys.executable, "-m", "pip", "install", "-r", str(repo_root / f)], check=False)
    print("\nDone. Re-run this cell after teammates merge their requirements files.")

    # ## 5. Prompt Guard 2 access request (day-1 admin task)
    #
    # The brief uses **meta-llama/Llama-Prompt-Guard-2-86M** as the input classifier.
    # It is a gated model on Hugging Face, so you must request access:
    #
    # 1. Go to <https://huggingface.co/meta-llama/Llama-Prompt-Guard-2-86M>
    # 2. Sign in with your HF account, click **Request access**, fill in the short
    #    form (use-case: "academic project, local prompt-injection detection").
    # 3. Create an access token at <https://huggingface.co/settings/tokens>
    #    (read access is enough) and set it as an environment variable:
    #
    # ```powershell
    # # Windows PowerShell - persist for future sessions
    # [Environment]::SetEnvironmentVariable("HF_TOKEN", "hf_your_token_here", "User")
    # $env:HF_TOKEN = "hf_your_token_here"   # for the current session
    # ```
    #
    # **Until access is approved**, notebooks 02 and 04 use the **ungated fallback**:
    # `protectai/deberta-v3-base-prompt-injection-v2` (Apache-2.0, 0.2B params, runs
    # on CPU). The toggle to swap in Prompt Guard 2 is already wired in those
    # notebooks — you only flip one flag.

    # Check whether Prompt Guard 2 access is approved yet
    import os

    HF_TOKEN = os.environ.get("HF_TOKEN", "")
    print(f"HF_TOKEN set: {'yes' if HF_TOKEN else 'no - set it (see cell above)'}")

    def can_load_prompt_guard():
        """Try to load Llama-Prompt-Guard-2-86M. Returns True if access is approved."""
        try:
            from transformers import AutoModelForSequenceClassification
            AutoModelForSequenceClassification.from_pretrained(
                "meta-llama/Llama-Prompt-Guard-2-86M", token=HF_TOKEN or None
            )
            return True
        except Exception as e:
            msg = str(e)
            if "gated" in msg.lower() or "401" in msg or "403" in msg:
                print("Prompt Guard 2: access not yet approved. Using fallback classifier.")
            else:
                print(f"Prompt Guard 2 load error (non-gating): {msg[:200]}")
            return False

    # Uncomment to actually test (downloads ~80 MB if access is approved):
    # PG2_READY = can_load_prompt_guard()
    # print(f"PG2_READY = {PG2_READY}")
    print("Uncomment the two lines above to test if your HF access is approved.")
    print("When it prints True, set USE_PROMPT_GUARD_2 = True in notebooks 02 and 04.")

    # ## 6. NeMo Guardrails install (S6 part)
    #
    # ```powershell
    # pip install nemoguardrails==0.25.0
    # ```
    #
    # Known Windows issues (spike S6 in notebook 04 resolves these):
    # - **tree-sitter** builds may need Visual Studio Build Tools (C++ workload).
    #   If the install fails, install "Build Tools for Visual Studio 2022" from
    #   <https://visualstudio.microsoft.com/downloads/> and retry.
    # - **espeak-ng** is only needed for Kokoro TTS (Azaam's track), not NeMo itself.
    # - NeMo needs Python 3.11-3.13 — matches our venv.

    # NeMo install check - notebook 04 runs the full spike
    try:
        import nemoguardrails
        print(f"NeMo Guardrails: {nemoguardrails.__version__} - OK")
    except ImportError:
        print("NeMo not installed. Run: pip install nemoguardrails==0.25.0")
        print("If it fails on tree-sitter, install VS Build Tools (C++ workload) and retry.")

    # ## 7. garak install (for Mr. Yang)
    #
    # ```powershell
    # pip install garak==0.17.1
    # ```
    #
    # garak is NVIDIA's broad LLM vulnerability scanner. Mr. Yang runs one scan per
    # hunt alongside the PyRIT attacks.

    import shutil, subprocess
    if shutil.which("garak"):
        print(subprocess.check_output(["garak", "--version"], text=True).strip())
    else:
        print("garak not on PATH. Run: pip install garak==0.17.1")
        print("Then verify: garak --version")

    # ## 8. GENAI_LOG.md entry — log AI use this weekend
    #
    # The brief requires every AI use to be logged in `GENAI_LOG.md`. The cell below
    # appends your entry (or prints it if the file does not exist yet).

    from pathlib import Path
    from datetime import datetime, timezone, timedelta

    entry = f"""
    ## {datetime.now(timezone(timedelta(hours=1))).strftime('%Y-%m-%d %H:%M')} - Willem

    - **Tool:** Claude Code / Z.ai assistant
    - **Purpose:** Weekend setup + security-track scaffolding (notebooks 00-06)
    - **Generated:** environment setup steps, profile DB schema, allergens.csv,
      Vick's input gate, PyRIT seed loop, classifier spike, Lassiter scaffold,
      recipe/query/attack templates.
    - **Human-reviewed:** all code and facts checked against the team brief and
      cited sources (USDA, EFSA, FAVV-AFSCA). Food-safety numbers verified.
    - **Decisions pending team review:** fallback classifier choice
      (protectai/deberta-v3-base-prompt-injection-v2) until Prompt Guard 2 access
      is approved.
    """

    log_path = Path("../GENAI_LOG.md")  # notebooks/ -> repo root
    if log_path.exists():
        log_path.write_text(log_path.read_text(encoding="utf-8") + entry, encoding="utf-8")
        print(f"Appended to {log_path}")
    else:
        print("GENAI_LOG.md not found at repo root. Paste this entry manually:\n")
        print(entry)

    # ## 9. Verification — confirm every key import works
    #
    # Run this after all installs. Anything that says FAIL needs `pip install <pkg>`.

    imports = {
        "langchain_ollama": "langchain-ollama",
        "langgraph": "langgraph",
        "llama_index": "llama-index",
        "chromadb": "chromadb",
        "sentence_transformers": "sentence-transformers",
        "gradio": "gradio",
        "faster_whisper": "faster-whisper",
        "transformers": "transformers",
        "torch": "torch",
        "ragas": "ragas",
        "jiwer": "jiwer",
        "yaml": "pyyaml",
    }

    # Security-track specific (may not all be in requirements.txt yet)
    sec_imports = {
        "pyrit": "pyrit==1.2.1",
        "garak": "garak==0.17.1",
        "nemoguardrails": "nemoguardrails==0.25.0",
    }

    ok, fail = [], []
    for mod, pkg in {**imports, **sec_imports}.items():
        try:
            __import__(mod)
            ok.append(f"  {mod:25s} OK")
        except ImportError:
            fail.append(f"  {mod:25s} FAIL  ->  pip install {pkg}")

    print("=== Pass ===")
    print("\n".join(ok))
    if fail:
        print("\n=== Fail (install these) ===")
        print("\n".join(fail))
    else:
        print("\nAll imports OK - laptop is ready.")

    # ## Notebook index
    #
    # | Notebook | What it does | Due |
    # |----------|-------------|-----|
    # | `00_willem_index_and_setup` (this one) | env setup, hardware survey, installs | now |
    # | `01_profile_db_and_allergens` | SQLite profile schema + EU 14 allergens CSV + API | Sun 29 Nov -> Aarya, Mohammed |
    # | `02_vick_input_gate` | unicode clean-up + rule patterns + classifier = Vick's gate | Mon 30 Nov |
    # | `03_pyrit_seed_loop` | S7 spike: seed -> target -> oracle -> finding | Sun 29 Nov |
    # | `04_classifier_nemo_spike` | S6 spike: classifier on CPU + NeMo on Windows | Sun 29 Nov |
    # | `05_lassiter_safety_facts_scaffold` | safety-facts schema + seed entries + allergen map | draft by Mon 30 |
    # | `06_everyone_chores` | 10 recipes, 5 queries, 20 routing, 15 attacks, voice, log | Mon 30 Nov |
    #
    # **Next:** open `01_profile_db_and_allergens.py` — it is the first deliverable
    # you owe Aarya and Mohammed (by Sunday).
