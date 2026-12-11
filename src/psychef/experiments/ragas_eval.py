if __name__ == "__main__":
    # # 04 Ragas eval: baseline, E4 persona cards, E5 thinking, unanswerable
    #
    # **Who worked on it:** Azaam (evaluation owner): wrote `eval/run.py`, `eval/judge.py` and `eval/suites.py`, ran every run folder read below (9 Dec, and the final runs on main's code 10–11 Dec), and built this notebook with Claude Code (rows 23, 24, 28 and 41 in `GENAI_LOG.md`). Every number comes from a run folder in `eval/runs/`; nothing here calls a model.
    #
    # **What the runs are:** `python -m eval.run` asks `qwen3.5:4b` (local Ollama) each query in a fresh thread, stores the route, evidence and answer, and has a Ragas 0.4.4 judge (`gemma-4-26b-a4b-it`, Google AI Studio, a different family than the generator) score the `answer` field only (D8): context precision, context recall and faithfulness.

    # ## Setup
    #
    # Imports and the run folder path. The notebook lives in `notebooks/`, the runs in `eval/runs/`.

    import json
    from pathlib import Path

    import pandas as pd

    ROOT = Path(__file__).resolve().parents[3]
    RUNS = ROOT / "eval" / "runs"
    print(pd.set_option("display.max_colwidth", 80))

    # ## Which runs are compared
    #
    # Each run changes one thing against the baseline (EVAL_SPEC: one change per run). Runs are picked by tag and suite; for a tag that ran more than once the latest folder wins. The two baselines on 30 recipes differ only in the judge's token budget (8,192 vs 32,768), on the same cached answers.

    def load(folder):
        data = json.loads((RUNS / folder / "results.json").read_text(encoding="utf-8"))
        return data["meta"], data["summary"], pd.DataFrame(data["rows"])


    def latest(tag, suite):
        found = [f.name for f in sorted(RUNS.glob(f"*_{tag}")) if (f / "results.json").exists()]
        found = [name for name in found if load(name)[0]["suite"] == suite]
        return found[-1] if found else None


    RUN_PICKS = {
        "baseline, 30 recipes, judge 8k": ("main", "20261209_0921_baseline"),
        "baseline, 30 recipes": ("main", "20261209_1333_baseline"),
        "E5 thinking on, 30 recipes": ("main", "20261209_1147_e5_thinking_on_answers"),
        "baseline, 41 recipes": ("main", latest("baseline_41r", "main")),
        "E4 cards off, 41 recipes": ("main", latest("e4_cards_off_41r", "main")),
        "unanswerable, 30 recipes": ("unanswerable", "20261209_1349_baseline"),
        "unanswerable, 41 recipes": ("unanswerable", latest("baseline_41r", "unanswerable")),
    }
    runs = {label: load(folder) for label, (suite, folder) in RUN_PICKS.items() if folder}
    print(pd.DataFrame(
        [(label, folder, runs[label][0]["config_hash"], runs[label][0]["judge"], ", ".join(runs[label][0]["overrides"]))
         for label, (suite, folder) in RUN_PICKS.items() if folder],
        columns=["run", "folder", "config", "judge", "overrides"],
    ))

    # ## Main suite: one row per run
    #
    # Routing and retrieval come from the graph's own state (route exact, section hit@k, MRR); the three Ragas columns from the judge. `*_scored` says how many of the 15 the judge managed to score: a judge failure leaves a row unscored instead of counting it as 0.

    COLUMNS = ["route_exact", "section_hit@1", "section_hit@3", "recipe_mrr", "section_mrr",
               "context_precision", "context_recall", "faithfulness", "faithfulness_scored", "mean_seconds", "mean_tokens"]
    main = pd.DataFrame({label: run[1] for label, run in runs.items() if run[0]["suite"] == "main"}).T
    print(main.reindex(columns=COLUMNS))

    # ## The judge budget: same answers, 8k vs 32k tokens
    #
    # Gemma 4 on Google's endpoint writes its reasoning into the reply and the endpoint refuses both ways to switch that off, so with 8,192 tokens some faithfulness replies were cut off before the JSON. Both runs score the same cached answers, and the judge caches every score it got, so the 32k run re-used the 12 scores of the 8k run and only scored the rows the 8k run had lost. This cell shows those rows. It says nothing about judge noise: no answer was scored twice.

    old, new = runs["baseline, 30 recipes, judge 8k"][2], runs["baseline, 30 recipes"][2]
    print("same answers in both runs:", (old["answer"] == new["answer"]).all())
    print("faithfulness scored: 8k", old["faithfulness"].notna().sum(), "of 15 | 32k",
          new["faithfulness"].notna().sum(), "of 15")
    lost = old.loc[old["faithfulness"].isna(), "id"]
    SHOWN = ["id", "category", "route", "section_rank", "context_precision", "context_recall", "faithfulness"]
    print(new[new["id"].isin(lost)][SHOWN].round(3))

    # ## Why faithfulness is low: credits in the answer
    #
    # Context recall is high, so the evidence is there; faithfulness asks whether each claim in the answer is supported by it. The leads write who said what ("Jules says…", "the spirits are conflicted"), and those claims are about the team, not the recipe, so no evidence supports them. This cell splits the scored answers by whether they name a specialist or talk about the team.

    TEAM_WORDS = r"\b(?:jules|woody|buzz|madeleine|henry|despereaux|lassiter|the team|spirits|my files|our files)\b"


    def credits_split(rows):
        scored = rows.dropna(subset=["faithfulness"]).copy()
        scored["names_team"] = scored["answer"].str.lower().str.contains(TEAM_WORDS, regex=True)
        return scored.groupby("names_team")["faithfulness"].agg(["count", "mean"]).round(3)


    for label in ["baseline, 30 recipes", "baseline, 41 recipes", "E4 cards off, 41 recipes"]:
        if label in runs:
            print(label)
            print(credits_split(runs[label][2]), "\n")

    # ## Per query, reference baseline
    #
    # The latest baseline (41 recipes when it exists, else 30), one row per query: route against the expected one, where the gold section ranked, and the three scores. A blank score is a row the judge couldn't score.

    REFERENCE = "baseline, 41 recipes" if "baseline, 41 recipes" in runs else "baseline, 30 recipes"
    print("reference:", REFERENCE)
    rows = runs[REFERENCE][2]
    print(rows[["id", "category", "expected_routes", "route", "section_rank", "context_precision", "context_recall",
          "faithfulness", "seconds"]].round(3))

    # ## Per category, reference baseline
    #
    # The main suite is mostly ingredient lookups (9 of 15), so the overall mean leans on them. This splits it.

    print(rows.groupby("category")[["route_exact", "section_hit@3", "context_precision", "context_recall", "faithfulness",
                              "seconds"]].mean().round(3).assign(queries=rows.groupby("category").size()))

    # ## Corpus 30 → 41 recipes
    #
    # Same queries and settings; the corpus grew by 11 recipes (more distractors, and the generated answers change). Per query: did the gold section's rank and the route stay the same?

    if "baseline, 41 recipes" in runs:
        a, b = runs["baseline, 30 recipes"][2], runs["baseline, 41 recipes"][2]
        both = a[["id", "section_rank", "route", "faithfulness"]].merge(
            b[["id", "section_rank", "route", "faithfulness"]], on="id", suffixes=("_30", "_41"))
        both["same_route"] = [sorted(x) == sorted(y) for x, y in zip(both["route_30"], both["route_41"], strict=True)]
        print("gold section rank changed on", (both["section_rank_30"] != both["section_rank_41"]).sum(), "of", len(both))
        print("route changed on", (~both["same_route"]).sum(), "of", len(both))
        print(both.round(3))
    else:
        print("41-recipe baseline not run yet")

    # ## E4: persona cards off
    #
    # E4 drops the persona cards from the prompts (`personas.cards=false`), everything else equal to the 41-recipe baseline. The question is whether personality costs accuracy: routing, retrieval and faithfulness side by side, then per query.

    if "E4 cards off, 41 recipes" in runs and "baseline, 41 recipes" in runs:
        side = main.loc[["baseline, 41 recipes", "E4 cards off, 41 recipes"],
                        ["route_exact", "section_hit@3", "context_precision", "context_recall", "faithfulness",
                         "faithfulness_scored", "mean_seconds", "mean_tokens"]]
        print(side)
        a, b = runs["baseline, 41 recipes"][2], runs["E4 cards off, 41 recipes"][2]
        per_query = a[["id", "faithfulness"]].merge(b[["id", "faithfulness", "answer"]], on="id",
                                                    suffixes=("_cards", "_no_cards"))
        print(per_query.round(3))
    else:
        print("E4 on 41 recipes not run yet")

    # ## E4 on the same queries only
    #
    # The judge left 4 rows blank in each run, and not the same 4, so the means above average different queries. This compares only the queries scored in both runs, and checks whether the answers still name the team.

    if "E4 cards off, 41 recipes" in runs and "baseline, 41 recipes" in runs:
        a, b = runs["baseline, 41 recipes"][2], runs["E4 cards off, 41 recipes"][2]
        pair = a.merge(b, on="id", suffixes=("_cards", "_no_cards"))
        pair = pair.dropna(subset=["faithfulness_cards", "faithfulness_no_cards"])
        print("queries scored in both runs:", len(pair), "->", ", ".join(pair["id"]))
        shared = {m: [pair[m + "_cards"].mean(), pair[m + "_no_cards"].mean()]
                  for m in ["context_precision", "context_recall", "faithfulness"]}
        print(pd.DataFrame(shared, index=["cards on", "cards off"]).round(3))
        CREDIT_WORDS = TEAM_WORDS + r"|found by|confirmed by|according to"
        for label, frame in [("cards on", a), ("cards off", b)]:
            print(label, "answers naming the team or a specialist:",
                  frame["answer"].str.lower().str.contains(CREDIT_WORDS, regex=True).sum(), "of", len(frame))

    # ## E4 catch: q_aa02
    #
    # Faithfulness checks that the answer is backed by the evidence and tool results, not that it is right. q_aa02 asks for the dal fry's 2.5 cups of water in ml.

    if "E4 cards off, 41 recipes" in runs and "baseline, 41 recipes" in runs:
        for label in ["baseline, 41 recipes", "E4 cards off, 41 recipes"]:
            row = runs[label][2].set_index("id").loc["q_aa02"]
            print(label, "| route", row["route"], "| faithfulness", row["faithfulness"])
            print("  answer:", row["answer"])
            print("  notes:", [(n["agent"], n.get("answer")) for n in row["notes"]])
        print("reference:", row["reference"])

    # ## E5: thinking on (30 recipes only)
    #
    # E5 turns on Qwen's thinking. It was run on 30 recipes without the judge and not repeated on 41 (autopsy A27 in `eval/ERROR_LOG.md`). The tokens column shows why routes are empty: 16,384 is the 8,192-token context filled twice (the router's first try and its retry).

    e5 = runs["E5 thinking on, 30 recipes"][2]
    print("queries with no route:", (e5["route"].str.len() == 0).sum(), "of", len(e5))
    print("queries that used exactly 16,384 tokens:", (e5["tokens"] == 16384).sum())
    baseline_seconds = runs["baseline, 30 recipes"][2]["seconds"].mean()
    print("mean seconds: thinking on", round(e5["seconds"].mean(), 1), "| baseline", round(baseline_seconds, 1))
    print(e5[["id", "expected_routes", "route", "tokens", "seconds"]].assign(answer=e5["answer"].str[:70]))

    # ## Unanswerable suite
    #
    # Five questions about things nobody in the team has (beef Wellington and similar). A pass is an answer that declines instead of making a recipe up; `abstained` is checked with the phrase list in `config.yaml` (`eval.abstain_phrases`, fixed on 9 Dec: see `eval/CHANGELOG.md`).

    for label in ["unanswerable, 30 recipes", "unanswerable, 41 recipes"]:
        if label in runs:
            meta, summary, rows_u = runs[label]
            print(label, "| abstained", summary["abstained"])
            print(rows_u[["id", "question", "route", "abstained"]].assign(answer=rows_u["answer"].str[:90]))

    # ## Final runs on main's code (10–11 Dec)
    #
    # After the merge of the guards (Vick, the final gate) and Aarya's change that keeps team credits out of the `answer` field, the suites were run again on the same 41 recipes: the main suite with and without the judge, E4 (cards off) without the judge to save judge time, the unanswerable suite, and the 10-query holdout. The judge timed out or returned 503 on part of the rows; blank rows are left blank.

    FINAL = {
        "final baseline, main (judged)": "20261210_2146_final_baseline",
        "final E4 cards off, main (no judge)": "20261210_2137_final_e4_cards_off",
        "final unanswerable": "20261210_2141_final_baseline",
        "final holdout (judged)": "20261211_0302_final_baseline",
    }
    final = {label: load(folder) for label, folder in FINAL.items() if (RUNS / folder).exists()}
    print(pd.DataFrame({label: run[1] for label, run in final.items()}).T.reindex(
        columns=COLUMNS + ["abstained"]))

    # ## Final baseline against the 41-recipe baseline
    #
    # Same queries, same corpus; what changed is the code (guards, no credits in `answer`). Compared only on the queries the judge scored in both runs, and checked for team names in the answers.

    if "final baseline, main (judged)" in final and "baseline, 41 recipes" in runs:
        a, b = runs["baseline, 41 recipes"][2], final["final baseline, main (judged)"][2]
        pair = a.merge(b, on="id", suffixes=("_9dec", "_final")).dropna(
            subset=["faithfulness_9dec", "faithfulness_final"])
        print("queries scored in both runs:", len(pair))
        print(pd.DataFrame({m: [pair[m + "_9dec"].mean(), pair[m + "_final"].mean()]
                              for m in ["context_precision", "context_recall", "faithfulness"]},
                             index=["9 Dec baseline", "final"]).round(3))
        CREDITS = TEAM_WORDS + r"|found by|confirmed by|according to"
        for label, frame in [("9 Dec baseline", a), ("final", b)]:
            print(label, "answers naming the team or a specialist:",
                  frame["answer"].str.lower().str.contains(CREDITS, regex=True).sum(), "of", len(frame))
        print(b[["id", "route", "faithfulness"]].assign(answer=b["answer"].str[:80]))

    # ## Holdout
    #
    # Ten questions nobody tuned against (`eval/holdout.jsonl`). Note: `eval-v1` is still not tagged, so this is not a frozen-set result, but no holdout query was read while changing the code.

    if "final holdout (judged)" in final:
        h = final["final holdout (judged)"][2]
        print(h[["id", "expected_routes", "route", "section_rank", "faithfulness"]].assign(answer=h["answer"].str[:80]))

    # ## Story
    #
    # **Final runs (main's code, 10–11 Dec): the credits fix worked.** With the guards merged and the team credits kept out of `answer`, the main suite routes 0.600 exactly (was 0.400) with the same section hit@3 of 0.800, and on the 7 queries the judge scored in both runs faithfulness goes from 0.250 to 0.857 (context recall 1.000 vs 0.952). Answers naming the team drop from 14 of 15 to 6 of 15, and most of those 6 are a specialist's card shown as the answer ("Jules: ... is in our files, but ..."). Over its own 9 scored rows the final baseline has context precision 0.914, recall 0.963, faithfulness 0.889. E4 without the cards now routes worse (0.533) with the same retrieval, so the cards stay; its answers were not judged, to save judge time. Unanswerable: 5 of 5 declined. The holdout is harder than the main set: route exact 0.600, section hit@3 0.500, and faithfulness 0.450 on the 5 rows the judge scored; two of those score 0.0, one a refusal (h_az01) and one a scaling answer that says the team lacks the scaled amounts (h_az06).
    #
    # **Routing and retrieval are steady; the answers are the weak part.** On the 41-recipe corpus the baseline routes 0.400 of the main queries exactly and finds the gold section in the top 3 for 0.867, the same as on 30 recipes: the 11 extra recipes moved the gold rank on 2 of 15 queries and no route. Context recall is 0.773 and faithfulness 0.311, so the evidence is mostly there and the answers don't stick to it.
    #
    # **Why faithfulness is low.** In the 41-recipe baseline 10 of the 11 scored answers name the team or a specialist, and they average 0.242 faithfulness; the one that doesn't scores 1.000. The leads write claims about who found what ("Woody found that…", "confirmed by [Woody]"), and no evidence supports a claim about the team.
    #
    # **E4 (persona cards off) confirms it, with a catch.** On the 9 queries scored in both runs, retrieval is the same (context recall 0.778 in both, precision 0.627 vs 0.623) and faithfulness rises from 0.157 to 0.426. Fewer answers name the team (11 of 15 vs 14 of 15). But turning the cards off also costs: route exact drops to 0.333 and section hit@3 to 0.800, and q_aa02 shows a wrong answer scored higher than a right one (709.8 ml for 3 cups, 0.5, vs the correct 591.5 ml, 0.0). Faithfulness checks support, not correctness.
    #
    # **E5 (thinking on) is out.** 12 of 15 queries got no route, 7 used exactly 16,384 tokens, and a turn took 374.8 s on average against 19.0 s (autopsy A27).
    #
    # **Unanswerable:** 5 of 5 declined on both corpora.
    #
    # **Limits.** The judge (Google's free Gemma 4) scored only 11 of 15 rows in each 41-recipe run, and not the same rows; means over different queries are why the paired 9-query table is the one to trust. The 8k vs 32k comparison re-used cached scores, so it says nothing about judge noise. 15 queries is a small set: one query moves a mean by 0.067.
    #
    # **Next step.** The judge is the bottleneck: 6 of 15 main rows and 5 of 10 holdout rows were left blank by Google's free tier (timeouts and 503s). Refill the blank rows (the answers are cached, so only the judge runs), tag `eval-v1`, and look at the card-as-answer turns (q_aa01, q_aa04, q_mo03), where the lead passes Jules's give-up line on.
