# S6 Spike Result — Classifier on CPU + NeMo on Windows

**Date:** 2026-12-02
**Owner:** Willem
**Hardware:** 8 GB GPU

## Classifier on CPU

| metric | value |
|--------|-------|
| model | protectai/deberta-v3-base-prompt-injection-v2 (0.2B, Apache-2.0) |
| device | CPU |
| mean latency | 123 ms |
| p50 latency | 119 ms |
| p95 latency | 187 ms |
| Prompt Guard 2 | pending HF access; toggle ready (USE_PROMPT_GUARD_2) |

**Decision:** classifier runs on CPU, does not compete for VRAM. OK for Tier 1.
The latency feeds E11.

## NeMo Guardrails on Windows

| metric | value |
|--------|-------|
| installed | True |
| version | 0.25.0 |

**Decision:** NeMo installs on Windows. The wrapper can proceed in Tier 2 (Sun 6 Dec).

## Next

- If NeMo OK: wire the config (section 5) in Tier 2 with real action handlers.
- If NeMo fails: focus on our own rails; note it for Bram at the checkpoint.
- Re-run the latency measurement after Tier 2 to compare guard-layer costs.
