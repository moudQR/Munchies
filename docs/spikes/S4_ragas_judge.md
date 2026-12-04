# Spike S4: Ragas 0.4.4 with a hosted judge (Azaam, 4 Dec 2026)

Ragas 0.4.4, judge through Google AI Studio's OpenAI-compatible endpoint, called from `eval/judge.py`. Only hand-written test samples were sent: no voice, no profiles.

## Result: passes, judge = `gemma-4-26b-a4b-it`

| Sample | Context Precision | Context Recall | Faithfulness | What we expected |
|---|---:|---:|---:|---|
| right answer, gold chunk retrieved | 1.00 | 1.00 | 1.00 | high, high, high |
| made-up answer ("500 ml milk and a cup of cream") | 1.00 | 1.00 | 0.00 | high, high, low |
| gold chunk not retrieved, agent abstains | 0.00 | 0.00 | 1.00 | low, low, no false claims |

9 of 9 scores match our own judgement (EVAL_SPEC §3 asks for this check on 10 query-metric pairs once real answers exist). Note: an abstention gets Faithfulness 1.0 (it claims nothing false), so unanswerable queries are scored by the abstention check, not by Ragas.

## How it's called (Ragas 0.4.4, not what most tutorials show)

- Metrics come from `ragas.metrics.collections` (`ContextPrecision`, `ContextRecall`, `Faithfulness`) and are scored one sample at a time with `await metric.ascore(...)`; the judge is built with `ragas.llms.llm_factory(model, client=AsyncOpenAI(...), mode=instructor.Mode.MD_JSON, max_tokens=...)`.
- Ragas sends Google models through LiteLLM, which isn't in our requirements. Google's OpenAI-compatible endpoint with the `openai` client works instead.
- `Mode.MD_JSON` (JSON parsed out of the text) is needed: Gemma 4 writes a `<thought>` section before the answer.
- `max_tokens` 1024 (Ragas's default) cut answers off because of that thinking; 8192 works.

## Speed, limits, cost

- ~90 s per sample (3 metrics) when the model isn't busy; the free tier often answers **503** (overloaded), so `eval/judge.py` retries with waits of 20, 40, 60 s ... (`judge.retries`, `judge.retry_wait_seconds` in `config.yaml`). Instructor's own retry gives up after one try.
- `gemma-4-31b-it` also works but took 37 s for a one-word reply and was busier; the 26B (a mixture-of-experts model with ~4B active) answered in under 2 s. Both are Gemma 4, a different family from our Qwen generator (D3).
- Free: no billing account on the key. A 20-query run ≈ 20 × 90 s ≈ 30 min plus retries.
- Every score is cached in `eval/cache/judge/` (gitignored) on (metric, judge model, question, answer, contexts, reference); a re-run of unchanged samples took 0 s and sent nothing.

## Still open

- The 10-pair agreement check on real answers after the first baseline.
- Run-to-run noise: judge the final config twice (EVAL_SPEC §3).
- Who runs the full battery: the key belongs to whoever runs it, in their own `.env`.
