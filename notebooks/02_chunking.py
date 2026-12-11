if __name__ == "__main__":
    # # 02 Chunking: E1 strategies, E2 top-k
    #
    # **Who worked on it:** Mohammed (data, chunking, E1, E2 owner).
    # - Wrote the chunkers C1–C4 and `psychef.ingest`, `psychef.retrieve`, `eval/e1_chunking.py` and `eval/compare_runs.py`.
    # - Curated r001–r010 and r021–r032, and ran every run folder read below (8 and 9 Dec).
    # - Built this notebook with Claude Code (`GENAI_LOG.md` rows 22–27).
    # - The 15 queries are by Azaam (`q_az`), Aarya (`q_aa`) and Mohammed (`q_mo`).
    #
    # Nothing here is typed by hand: every number comes from a run folder in `eval/runs/` (EVAL_SPEC §5.3).
    #
    # **Read with care:**
    # - E1 and E2 are **retrieval-only**: no model answers, so no Ragas.
    # - **15 queries** is a small set: one query is **6.7 points** of a hit rate.
    # - Only **2** queries need more than one section of a recipe.
    # - The set isn't frozen yet (`eval-v1`); Willem's 5 queries are still missing.

    # ## Setup
    #
    # Imports and the path to the run folders. The notebook lives in `notebooks/`, the runs in `eval/runs/`. Colours match `03_routing`.

    import json
    from pathlib import Path

    import matplotlib.pyplot as plt
    import pandas as pd

    ROOT = Path(__file__).resolve().parents[1]
    RUNS = ROOT / "eval" / "runs"
    TEXT, TEXT_SECONDARY, SERIES_1 = "#191919", "#666666", "#257de0"
    print(RUNS.relative_to(ROOT))

    # ## The run folders
    #
    # Named by hand so that a later run can't silently change this notebook.
    # - **E1** runs every chunking strategy with `top_k` 5.
    # - **E2** runs the chosen strategy, C2, with `top_k` 3, 5 and 8.
    # - Both were run twice: on the **20 recipes** of 8 Dec, and again on the **32 recipes** of 9 Dec (r021–r032 added). Same 15 queries and same embedder each time; the only change is the corpus.
    #
    # The 20-recipe E1 run used the old name `fragmentation` for the multi-section tag, so Aarya's `multi_chunk` query wasn't counted in its multi-section column. The 9 Dec runs count both (`docs/reports/2026-12-09_small_fixes.md`).

    E1 = {"20 recipes": "20261208_1630_e1_chunking_15q", "32 recipes": "20261209_1011_e1_chunking_32r"}
    E2 = {3: "20261209_1011_e2_c2_top3_32r", 5: "20261209_1012_e2_c2_top5_32r", 8: "20261209_1012_e2_c2_top8_32r"}


    def load(name):
        run = json.loads((RUNS / name / "results.json").read_text(encoding="utf-8"))
        for summary in run["summary"].values():
            if "fragmentation_all_sections" in summary:
                summary["multi_chunk_all_sections"] = summary.pop("fragmentation_all_sections")
        return run


    e1 = {label: load(name) for label, name in E1.items()}
    e2 = {k: load(name) for k, name in E2.items()}
    print(pd.DataFrame(
        [
            {
                "run": name,
                "config": run["meta"]["config_hash"],
                "embedder": run["meta"]["embedder"],
                "top_k": run["meta"]["top_k"],
                "queries": len(run["meta"]["query_ids"]),
                "c2 nodes": run["summary"]["c2"]["nodes"],
            }
            for name, run in [(E1[label], e1[label]) for label in E1] + [(E2[k], e2[k]) for k in E2]
        ]
    ).set_index("run"))

    # ## The queries
    #
    # Every query names the recipe it's about (`gold_recipe_ids`) and the section that holds the answer (`gold_sections`: overview, ingredients, steps, notes).
    # - A **recipe hit** means a chunk of the right recipe came back.
    # - A **section hit** means a chunk holding the right *section* of it came back. That is what the specialist needs to answer.

    queries = []
    for path in e1["32 recipes"]["meta"]["query_files"]:
        queries += [json.loads(line) for line in (ROOT / path).read_text(encoding="utf-8").splitlines() if line.strip()]
    queries = [q for q in queries if q["id"] in e1["32 recipes"]["meta"]["query_ids"]]
    print(pd.DataFrame(
        [
            {
                "id": q["id"],
                "question": q["question"],
                "gold recipe": ", ".join(q["gold_recipe_ids"]),
                "gold sections": ", ".join(q["gold_sections"]),
                "tags": ", ".join(q["tags"]),
            }
            for q in queries
        ]
    ).set_index("id"))

    # ## The four strategies
    #
    # | | Strategy | How a recipe is cut |
    # |---|---|---|
    # | C1 | fixed size | every 128, 256 or 512 tokens with a 20-token overlap, ignoring the recipe's structure |
    # | C2 | section-aware | one chunk per section (overview, ingredients, steps in groups of 5, notes), each starting with the recipe title |
    # | C3 | semantic | split where the embedding similarity between sentences drops (95th percentile) |
    # | C4 | hierarchical | 512 → 256 → 128-token levels; only the 128 leaves are searched, and leaves of the same parent are merged back up (auto-merging) |
    #
    # ## E1 on 32 recipes
    #
    # Same 15 queries, `top_k` 5, every strategy on its own Chroma collection. Context tokens are the tokens the specialist would read per question: the cost side.

    COLUMNS = [
        "recipe_hit@1",
        "recipe_mrr",
        "section_hit@1",
        "section_hit@3",
        "section_mrr",
        "multi_chunk_all_sections",
        "mean_context_tokens",
        "nodes",
    ]
    e1_table = pd.DataFrame(e1["32 recipes"]["summary"]).T[COLUMNS]
    print(e1_table)

    # Quality against cost in one picture. One series, so one colour and no legend.
    # - **Up** is a better section MRR: the right section ranks higher.
    # - **Left** is fewer tokens per question.
    # The best strategy sits top-left.

    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    x = e1_table["mean_context_tokens"].astype(float)
    y = e1_table["section_mrr"].astype(float)
    ax.scatter(x, y, s=60, color=SERIES_1, zorder=3)
    for name in e1_table.index:
        ax.annotate(name, (x[name], y[name]), xytext=(7, -3), textcoords="offset points", color=TEXT, fontsize=9)
    ax.set_xlabel("mean context tokens per question (top 5)", color=TEXT_SECONDARY)
    ax.set_ylabel("section MRR", color=TEXT_SECONDARY)
    ax.set_ylim(0.45, 1.05)
    ax.set_xlim(0, x.max() * 1.18)
    ax.set_title("E1: right section against tokens read, 32 recipes", color=TEXT, loc="left")
    ax.grid(color="#e6e6e6", linewidth=0.8)
    ax.tick_params(colors=TEXT_SECONDARY, length=0)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    plt.tight_layout()
    plt.show()

    # ## What 12 more recipes changed
    #
    # The one change between the two E1 runs is the corpus: 20 → 32 recipes, so more chunks compete for the top 5. The queries still point only at r001–r020, so the new recipes can only act as **distractors**. A strategy that holds up here should hold up as the corpus grows.

    change = pd.DataFrame(
        {
            f"{metric} ({label})": pd.DataFrame(e1[label]["summary"]).T[metric]
            for metric in ("recipe_hit@1", "section_mrr", "mean_context_tokens")
            for label in E1
        }
    )
    print(change)

    # ## Where the strategies miss
    #
    # For each strategy, the queries where the right recipe or the right section wasn't first, or where a multi-section query didn't get all its sections in the top 5. `hits` shows the top 3 as (recipe, section, similarity). C1, C3 and C4 chunks have no single section, so they show as `mixed`.

    question = {q["id"]: q["question"] for q in queries}
    misses = []
    for strategy in ("c2", "c4", "c1_512", "c3"):
        for row in e1["32 recipes"]["details"][strategy]:
            if row["recipe_rank"] != 1 or row["section_rank"] != 1 or not row["all_sections_in_top_k"]:
                misses.append(
                    {
                        "strategy": strategy,
                        "id": row["id"],
                        "question": question[row["id"]],
                        "recipe rank": row["recipe_rank"],
                        "section rank": row["section_rank"],
                        "all sections": row["all_sections_in_top_k"],
                        "hits": row["hits"][:3],
                    }
                )
    pd.set_option("display.max_colwidth", 80)
    print(pd.DataFrame(misses).set_index(["strategy", "id"]))

    # ## E2: top-k on C2
    #
    # C2 is fixed; only `top_k` changes (3, 5, 8).
    # - A bigger k hands the specialist more chunks, which helps when the right section ranks low or an answer needs several sections.
    # - The cost is more tokens per call (the 4b model's context is 8192 tokens, `runtime.num_ctx`) and more off-topic text.

    e2_table = pd.DataFrame({k: run["summary"]["c2"] for k, run in e2.items()}).T
    e2_table.index.name = "top_k"
    print(e2_table[
        ["recipe_hit@1", "section_hit@1", "section_hit@3", "section_mrr", "multi_chunk_all_sections", "mean_context_tokens"]
    ])

    # The ranks don't depend on k (k only cuts the same ranked list shorter or longer), so the question is whether any query's right section ranks below 3. If none does, k = 3 loses nothing on this set.

    ranks = pd.Series({row["id"]: row["section_rank"] for row in e2[8]["details"]["c2"]}, name="section rank (k=8)")
    print("worst section rank over the 15 queries:", ranks.max())
    print("queries whose section ranks below 3:", list(ranks[ranks > 3].index))
    print(
        "tokens per question, k=3 vs k=5:",
        e2_table.loc[3, "mean_context_tokens"],
        "vs",
        e2_table.loc[5, "mean_context_tokens"],
    )

    # ## Story
    #
    # - **C2 (section-aware) is the right default.**
    #   - On 32 recipes it finds the right recipe first for every query.
    #   - It puts the right section first for 13 of 15 (section MRR 0.933) and has both sections of both multi-section queries in its top 5.
    #   - It reads the fewest tokens: about 400 per question.
    #   - C1-512 scores a perfect section MRR, but only because its chunks are so large that one of them holds most of a recipe. That costs almost 4× the tokens, which crowds the 4b model's context.
    #   - C2's two misses rank the right section 2nd: the "overview" chunk wins when the question names the dish ("…to make shakshuka", "…the dumplings for the beef stew").
    # - **C4 and C3 got worse with a bigger corpus; C2 didn't.** After merging, C4 returns one large mixed chunk per recipe, so its top 5 fill up with other recipes. With 12 more recipes it lost the right recipe once (q_mo02) and dropped from section MRR 0.8 to 0.767; C3 dropped from 0.717 to 0.671. C2 kept the same scores on 20 and 32 recipes.
    # - **E2 hits a ceiling.** k = 3, 5 and 8 give the same hits and MRR, because the right section is always in the top 2. A larger k only adds tokens: about 257 per question at k = 3 against 400 at k = 5. On retrieval alone, k = 3 loses nothing on this set.
    #   - But 15 queries, with only 2 multi-section ones, are too few to prove that a harder question won't need k = 5.
    #   - The decision waits for the Ragas run (Azaam's runner): it shows whether the *answers* change, not just the ranks.
    # - **Next:**
    #   - Keep `retrieval.chunking: c2`.
    #   - Decide `top_k` from Ragas once `eval-v1` is frozen with all 20 main queries (Willem's 5 are missing).
    #   - Rerun this notebook on the frozen set.
    #   - E6 (re-ranker) and E8 (embedder) are Tier 3: the retrieval ranks are already near the ceiling, so they have little room to show a gain on this set.
