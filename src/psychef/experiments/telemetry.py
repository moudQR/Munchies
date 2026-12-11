if __name__ == "__main__":
    # # 06 Telemetry: where a turn's time goes on `qwen3.5:4b`
    #
    # **Who worked on it:** Azaam (telemetry owner): wrote `src/psychef/telemetry.py` (the SQLite tables and the LangChain callback that logs every model call), and built this notebook with Claude Code (row 28 in `GENAI_LOG.md`). The data is `storage/telemetry.db` as filled by the eval runs of 8 and 9 Dec on an RTX 4050 laptop (6 GB); `storage/` isn't committed, so a fresh clone has to run `python -m eval.run` first.

    # ## Setup
    #
    # Opens the telemetry database read-only and reads the run folders, so each config hash in the database gets the name of the run it came from.

    import json
    import sqlite3
    from pathlib import Path

    import pandas as pd

    ROOT = Path(__file__).resolve().parents[3]
    db = sqlite3.connect(f"file:{ROOT / 'storage' / 'telemetry.db'}?mode=ro", uri=True)


    def table(sql):
        return pd.read_sql_query(sql, db)


    folders = {}
    for summary in sorted((ROOT / "eval" / "runs").glob("*/summary.json")):
        meta = json.loads(summary.read_text(encoding="utf-8")).get("meta", {})
        if "config_hash" in meta:
            folders.setdefault(meta["config_hash"], []).append(summary.parent.name)
    # one config can serve several run folders (a smoke test, then the full run on the same settings)
    labels = {config: " + ".join(names) for config, names in folders.items()}

    # ## What is logged
    #
    # One row per table. The callback fills `llm_calls` on every model call and the runner fills `turns`; `tool_calls`, `retrievals` and `guards` have logging functions in `telemetry.py`, but nothing in the graph calls them yet, so they are empty and the timings of MCP tools, Chroma and the guards are not in this notebook.

    print(pd.DataFrame(
        [(name, db.execute(f"select count(*) from {name}").fetchone()[0])
         for name in ["llm_calls", "turns", "tool_calls", "retrievals", "guards", "voice"]],
        columns=["table", "rows"],
    ))

    # ## Turns per run
    #
    # The config hash ties every row to a run folder. A run that re-used cached answers logs nothing new, so only the runs that really asked the model appear.

    turns = table("select * from turns")
    turns["run"] = turns["config_hash"].map(labels).fillna("(no run folder)")
    print(turns.groupby("run").agg(
        turns=("turn_id", "count"),
        median_s=("total_ms", lambda ms: round(ms.median() / 1000, 1)),
        max_s=("total_ms", lambda ms: round(ms.max() / 1000, 1)),
        median_tokens=("total_tokens", "median"),
        vram_mb=("vram_used_mb", "max"),
    ))

    # ## Model calls per node
    #
    # Every turn makes several model calls: the lead routes (`lead_route`), each routed specialist writes a note, and the lead writes the answer (`lead_answer`). Median and 90th percentile instead of the mean, because a few runaway calls (next section) would swamp a mean. `thinking` splits off the E5 run.

    calls = table("select * from llm_calls")
    calls["run"] = calls["config_hash"].map(labels).fillna("(no run folder)")
    print(calls.groupby(["thinking", "node"]).agg(
        calls=("total_ms", "count"),
        median_s=("total_ms", lambda ms: round(ms.median() / 1000, 2)),
        p90_s=("total_ms", lambda ms: round(ms.quantile(0.9) / 1000, 2)),
        max_s=("total_ms", lambda ms: round(ms.max() / 1000, 1)),
        median_out_tokens=("completion_tokens", "median"),
        median_tok_per_s=("tokens_per_s", "median"),
        median_ttft_s=("ttft_ms", lambda ms: round(ms.median() / 1000, 2)),
        failed=("ok", lambda ok: int((ok == 0).sum())),
    ))

    # ## Where a turn's time goes (thinking off)
    #
    # Share of all model time per node, thinking off only. The router is one call per turn but the specialists' notes can be several, so this shows which node to make faster first.

    off = calls[calls["thinking"] == 0]
    share = off.groupby("node")["total_ms"].sum().sort_values(ascending=False)
    print(pd.DataFrame({"seconds": (share / 1000).round(1), "share": (share / share.sum()).round(3)}))

    # ## Runaway calls
    #
    # Calls that took over a minute come in two kinds. With many output tokens, the model kept writing: only the lead's answer has an output cap (`answer_max_tokens`), so a JSON call with thinking on can generate until the 8,192-token context is full. With few output tokens at a very low tokens/s, the model wasn't writing much; the laptop's GPU slowed down (power state, or memory spilling into shared RAM).

    slow = calls[calls["total_ms"] > 60_000].copy()
    slow["seconds"] = (slow["total_ms"] / 1000).round(1)
    slow["kind"] = ["context filled" if tokens > 2000 else "GPU stall" for tokens in slow["completion_tokens"]]
    share = slow["total_ms"].sum() / calls["total_ms"].sum()
    print(len(slow), "of", len(calls), "calls over 60 s; they hold", round(share, 3), "of all model time")
    print(slow.groupby(["kind", "thinking"]).size().to_string())
    SHOWN = ["run", "node", "thinking", "prompt_tokens", "completion_tokens", "tokens_per_s", "seconds", "kind"]
    print(slow[SHOWN].sort_values("seconds", ascending=False))

    # ## Voice
    #
    # `voice` holds one row per speech-to-text or text-to-speech step (no audio, only timings). The eval runs are text, so this is only what the app logged during the voice spike; E10 fills it with the recorded questions.

    print(table("select ts, direction, model, audio_seconds, ms, real_time_factor, chars from voice"))

    # ## Story
    #
    # **What is logged.** 377 model calls over 94 turns. `tool_calls`, `retrievals` and `guards` hold 0 rows: the tables exist but nothing calls `log_tool_call`, `log_retrieval` or `log_guard` yet, so this notebook can't show tool or guard latency. Turns answered from the eval cache aren't logged again, which is why the E4 41-recipe folder shows only 4 turns.
    #
    # **With thinking off a call is short.** Every node has a median of 1.3–3.1 s, about 39–46 tokens/s, and the first token within 1.7 s. The router writes the most (median 98 output tokens); the lead's answer is capped and stays near 56.
    #
    # **Where the time goes.** With thinking off, Jules (retrieval plus the recipe answer) holds 0.586 of the model time, then the router (0.166) and the lead's answer (0.131). Jules's share includes one 1,030.2 s call: the GPU stall of q_aa02 in the 41-recipe baseline, 78 tokens at 0.1 tokens/s. Without it Jules would still lead, as the node that runs on almost every turn.
    #
    # **The slow calls are two different problems.** 29 of 377 calls took over 60 s and they hold 0.867 of all model time. 27 are "context filled" calls with thinking on (the router writing about 7,400 tokens until the 8,192-token context runs out, autopsy A27); 2 are GPU stalls with thinking off. The first is a setting (thinking stays off); the second is the laptop, and it is why the 41-recipe baseline's mean is 91.35 s while its median turn is 10.9 s.
    #
    # **Voice:** only 1 TTS row (1.77 s of audio in 10,800.7 ms, real-time factor 6.1), too little to say anything about voice latency.
    #
    # **Next step.** Wire `log_tool_call`, `log_retrieval` and `log_guard` (tools and retrieval are ours, the guards are Willem's) so the next runs show where Jules's time goes between search and generation, and report medians next to means in the results table so one stall doesn't drive the headline.
