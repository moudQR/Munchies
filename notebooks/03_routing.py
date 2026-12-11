if __name__ == "__main__":
    # # 03 Routing: E3 routers, E9 lead switch, E7 local cost
    #
    # **Who worked on it:** Aarya (E3, E7, E9 owner): wrote `eval/e3_routing.py`, `eval/e7_profile.py` and `eval/e9_leads.py`, ran every run folder read below (6, 8 and 9 Dec), and built this notebook with Claude Code (the rows in `GENAI_LOG.md`). Nothing here is typed by hand: every number comes from a run folder in `eval/runs/` (EVAL_SPEC §5.3).
    #
    # **Read with care:** the routing set has **40 of its 80 utterances** (Azaam's and Aarya's), split 20 train / 20 test, and the E9 answer runs use the **15 ground-truth queries** written so far (Azaam's 5, Aarya's 5, Mohammed's 5). One test utterance is **5 points** of exact accuracy and one query is almost 7, so differences of one or two are noise. The final E3 and E9 runs wait for the full sets and the `eval-v1` freeze.

    # ## Setup
    #
    # Imports, and the path to the run folders. The notebook lives in `notebooks/`, the runs in `eval/runs/`.

    import json
    from pathlib import Path

    import matplotlib.pyplot as plt
    import pandas as pd
    from matplotlib.colors import LinearSegmentedColormap

    ROOT = Path(__file__).resolve().parents[1]
    RUNS = ROOT / "eval" / "runs"
    TEXT, TEXT_SECONDARY, SERIES_1 = "#191919", "#666666", "#257de0"
    BLUE_RAMP = ["#ffffff", "#cce3fd", "#84b9f3", "#338ced", "#1b64be", "#0e3d7e"]
    print(RUNS.relative_to(ROOT))

    # ## The run folders
    #
    # Named by hand so a later run can't silently change this notebook; each is printed with its model, lead and config hash. The 13:31, 13:34 and 13:56 runs share a config (same routing prompt). The 19:19 run is **one change** later: the routing prompt names Buzz's `pantry_action` values (autopsy A6 in `eval/ERROR_LOG.md`).

    E3_RUNS = {
        "Shawn 4b": "20261206_1331_e3_routing_shawn_40",
        "Gus 4b (E9)": "20261206_1334_e9_routing_gus_40",
        "Shawn 2b (E7)": "20261206_1356_e7_routing_2b_40",
        "Shawn 4b + pantry_action": "20261206_1919_e3_routing_shawn_40_pantry_action",
    }
    E7_PROFILE = "20261206_1354_e7_profile_rtx4050"


    def load(name):
        return json.loads((RUNS / name / "results.json").read_text(encoding="utf-8"))


    e3 = {label: load(name) for label, name in E3_RUNS.items()}
    print(pd.DataFrame(
        [
            {
                "run": label,
                "model": run["meta"]["model"],
                "lead": run["meta"]["lead"],
                "config": run["meta"]["config_hash"],
                "train": run["meta"]["train"],
                "test": run["meta"]["test"],
            }
            for label, run in e3.items()
        ]
    ).set_index("run"))

    # ## E3: three routers on the same 20 test utterances
    #
    # The LLM router is the lead's own routing call. The embedding router lets the k nearest **train** utterances vote (bge-small, zero model tokens). The hybrid uses the embedding vote when it is confident enough and asks the LLM otherwise. k, the vote share and the hybrid's bar were tuned on the train split only, with leave-one-out; the test split was used once.

    def router_table(run):
        rows = []
        for router, s in run["summary"].items():
            rows.append(
                {
                    "router": router,
                    "exact": s["exact"],
                    "single-route": s["exact_single"],
                    "multi-route": s["exact_multi"],
                    "macro-F1": s["macro_f1"],
                    "tokens/call": s["mean_tokens"],
                    "ms/call": s["mean_ms"],
                    "model calls": s["model_calls"],
                }
            )
        return pd.DataFrame(rows).set_index("router")


    base = e3["Shawn 4b"]
    print("tuned on train:", base["meta"]["tuned_on_train"])
    print(router_table(base))

    # ## E3: F1 per route
    #
    # Where each router goes wrong. The embedding router is starved with 2 or 3 train examples per route; the LLM router is weakest on Jules, because it adds Jules to questions that name a dish but belong to another desk (basmati to Henry, scaling the dal to Woody).

    print(pd.DataFrame({router: s["f1"] for router, s in base["summary"].items()}).T)

    # ## E3: what the LLM router picked for single-route utterances
    #
    # Rows are the gold route, columns what the router chose; every gold route keeps its column, so a right answer sits on the diagonal. `multi` means it picked more than one specialist where one was enough. The 4 multi-route test utterances are left out here: none of the routers got one exactly right in this run.

    def confusion_frame(summary):
        confusion = summary["confusion_single"]
        gold = list(confusion)
        seen = {predicted for row in confusion.values() for predicted in row}
        columns = gold + sorted(seen - set(gold))
        return pd.DataFrame([[confusion[g].get(p, 0) for p in columns] for g in gold], index=gold, columns=columns)


    frame = confusion_frame(base["summary"]["llm"])
    fig, ax = plt.subplots(figsize=(6.4, 4.6))
    cmap = LinearSegmentedColormap.from_list("blue", BLUE_RAMP)
    ax.imshow(frame.values, cmap=cmap, vmin=0, vmax=max(2, frame.values.max()))
    ax.set_xticks(range(len(frame.columns)), frame.columns, rotation=35, ha="right", color=TEXT_SECONDARY)
    ax.set_yticks(range(len(frame.index)), frame.index, color=TEXT_SECONDARY)
    ax.set_xticks([x - 0.5 for x in range(1, len(frame.columns))], minor=True)
    ax.set_yticks([y - 0.5 for y in range(1, len(frame.index))], minor=True)
    ax.grid(which="minor", color="white", linewidth=2)
    ax.tick_params(which="both", length=0)
    for spine in ax.spines.values():
        spine.set_visible(False)
    for (row, column), value in pd.DataFrame(frame.values).stack().items():
        if value:
            ax.text(column, row, value, ha="center", va="center", color="white" if value >= 2 else TEXT, fontsize=10)
    ax.set_xlabel("picked by the LLM router (Shawn, qwen3.5:4b)", color=TEXT_SECONDARY)
    ax.set_ylabel("gold route", color=TEXT_SECONDARY)
    ax.set_title("E3: single-route test utterances (n = 16)", color=TEXT, loc="left")
    plt.tight_layout()
    plt.show()
    print(frame)

    # ## E3, one change later: the routing prompt names the pantry actions
    #
    # Same 20 test utterances, same model and lead; the only change the router sees is one line in the routing prompt. The `config_hash` differs too, because it hashes all of `config.yaml`, which also gained Buzz's per-action tools and each desk's CASE fields; the router reads neither. The LLM router's exact score moves by one utterance: inside the noise. Its cost per call goes up by the tokens of that line.

    after = e3["Shawn 4b + pantry_action"]
    print(pd.DataFrame(
        {
            "before (13:31)": router_table(base).loc["llm"],
            "after (19:19)": router_table(after).loc["llm"],
        }
    ))

    # ## E9 (routing half): does the lead change the route?
    #
    # Shawn and Gus route with the same model, the same specialist list and the same routing task; only the persona card in the prompt differs. The Faithfulness half of E9 needs the eval runner and the judge, so it isn't here yet.

    print(pd.DataFrame(
        {
            "Shawn": router_table(e3["Shawn 4b"]).loc["llm"],
            "Gus": router_table(e3["Gus 4b (E9)"]).loc["llm"],
        }
    ))

    # The same score can hide different routes, so the two leads are also compared utterance by utterance: which specialists each one picked for the same test utterance.

    gus_rows = {row["id"]: row for row in e3["Gus 4b (E9)"]["details"]}
    paired = [
        {
            "id": row["id"],
            "text": row["text"],
            "gold": ", ".join(row["gold"]),
            "Shawn": ", ".join(row["llm"]),
            "Gus": ", ".join(gus_rows[row["id"]]["llm"]),
        }
        for row in e3["Shawn 4b"]["details"]
    ]
    different = [row for row in paired if set(row["Shawn"].split(", ")) != set(row["Gus"].split(", "))]
    print(f"same specialists picked: {len(paired) - len(different)} of {len(paired)}")
    print(pd.DataFrame(different).set_index("id"))

    # ## E3 on 8 Dec: one routing line, a repeat, and two code rules
    #
    # The 15:04 run is **one change** after 19:19: Woody's routing line shows how substitution questions sound. 15:07 repeats 15:04 with nothing changed, to see the noise. 15:43 and 15:56 add a rule **in code**, not in the prompt: Jules is dropped from a pure substitution question with no dish named (`leads.without_idle_jules`; 15:56 is the narrowed version after the Codex review). The config hash doesn't move for those two, because the rule is code, not `config.yaml`; the run label names the change.

    E3_DEC8 = {
        "6 Dec 19:19 (before)": "20261206_1919_e3_routing_shawn_40_pantry_action",
        "8 Dec 15:04 substitutes line": "20261208_1504_e3_routing_shawn_40_substitutes",
        "8 Dec 15:07 same, repeated": "20261208_1507_e3_routing_shawn_40_substitutes_repeat",
        "8 Dec 15:43 + idle Jules rule": "20261208_1543_e3_routing_shawn_40_idle_jules",
        "8 Dec 15:56 rule narrowed": "20261208_1556_e3_routing_shawn_40_pure_swap",
    }
    dec8 = {label: load(name) for label, name in E3_DEC8.items()}
    print(pd.DataFrame(
        [
            {
                "run": label,
                "config": run["meta"]["config_hash"],
                "train exact": run["meta"].get("llm_train_exact"),
                "test exact": run["summary"]["llm"]["exact"],
                "multi-route": run["summary"]["llm"]["exact_multi"],
                "macro-F1": run["summary"]["llm"]["macro_f1"],
                "tokens/call": run["summary"]["llm"]["mean_tokens"],
            }
            for label, run in dec8.items()
        ]
    ).set_index("run"))

    # The repeat only counts as a noise check if it routed every test utterance the same way, so the two runs are compared utterance by utterance.

    first = {row["id"]: row["llm"] for row in dec8["8 Dec 15:04 substitutes line"]["details"]}
    again = {row["id"]: row["llm"] for row in dec8["8 Dec 15:07 same, repeated"]["details"]}
    same = sum(set(first[key]) == set(again[key]) for key in first)
    print(f"15:04 and its repeat picked the same specialists on {same} of {len(first)} test utterances")

    # ## E9 (answer half): Shawn and Gus answer the same ground-truth queries
    #
    # `eval/e9_leads.py` runs every query through the real graph twice, once per lead, on a fresh thread each time, and saves the answer, the contexts (evidence texts and the tool results that worked), the route and the cards. The Ragas judge (Context Precision, Context Recall, Faithfulness) scores a saved run later with `--score`, because it is the only hosted part and its key isn't set up yet; until then the judged columns are empty and **no Faithfulness number is claimed**. What this measures now: route exact against the query's expected routes, whether the gold recipe reached the evidence, answer length, tokens and seconds.
    #
    # Two runs: the first E9 run, and the run after the fix from autopsy A24 (Jules no longer calls a recipe "not in our files" when this turn's filters removed it or code found its title; the run between them, with only the first part of that fix, is in `eval/ERROR_LOG.md`). The second run also saves the cards. The fix touches neither routing nor retrieval, so those two columns should not move.

    E9_RUNS = {"before A24": "20261209_0110_e9_leads_15", "after A24": "20261209_0130_e9_leads_15_a24_full"}
    e9 = {label: load(name) for label, name in E9_RUNS.items()}
    for label, run in e9.items():
        print(label, run["meta"]["label"], run["meta"]["config_hash"], run["meta"]["models"], "judge:", run["meta"]["judge"])
    print(pd.DataFrame(
        [
            {"run": label, "lead": lead, **{key: s[key] for key in ("queries", "route_exact", "gold_found", "judged")},
             "words": s["mean_answer_words"], "tokens": s["mean_tokens"], "seconds": s["mean_seconds"]}
            for label, run in e9.items()
            for lead, s in run["summary"].items()
        ]
    ).set_index(["run", "lead"]))

    # Per query, after the fix: did each lead's router pick the expected specialists, and what did each lead answer. A route can miss and the answer still be right (an extra desk that adds nothing), so the answers are shown next to the reference.

    after = e9["after A24"]["rows"]
    by_lead = {lead: {row["id"]: row for row in after if row["lead"] == lead} for lead in ("shawn", "gus")}
    pd.set_option("display.max_colwidth", 90)
    print(pd.DataFrame(
        [
            {
                "id": key,
                "reference": row["reference"][:90],
                "Shawn route": "ok" if row["route_exact"] else "+".join(row["route"]),
                "Shawn answer": row["answer"].replace("\n", " / ")[:90],
                "Gus route": "ok" if by_lead["gus"][key]["route_exact"] else "+".join(by_lead["gus"][key]["route"]),
                "Gus answer": by_lead["gus"][key]["answer"].replace("\n", " / ")[:90],
            }
            for key, row in by_lead["shawn"].items()
        ]
    ).set_index("id"))

    # The two dish questions the filters touch (a dairy-free friend and the shakshuka, gluten-free and the silken tofu), before and after the fix: what Jules's card said in the second run.

    for row in after:
        if row["id"] in ("q_aa04", "q_mo03"):
            for card in row["notes"]:
                if card["agent"] == "jules":
                    print(row["lead"], row["id"], "|", card["answer"])

    # ## E7: what local costs on this laptop (Zero-Cloud)
    #
    # RTX 4050 Laptop 6 GB, 16 GB RAM, `num_ctx` 4096, thinking off, other apps open. Speed comes from a fixed 120-word prompt timed warm (median of 3); seconds per turn from the same five demo questions through the real graph with both MCP servers up, **five turns per model, one run**. Retrieval was warmed up once before any model was timed. VRAM is the whole card (pynvml), other apps included.

    profile = load(E7_PROFILE)
    print("machine:", profile["meta"]["machine"])
    print("retrieval warm-up before timing (ms):", profile["meta"]["retrieval_warmup_ms"])
    columns = [
        "model", "quantization", "size_mb", "on_gpu_share", "vram_before_mb", "vram_loaded_mb", "cold_load_ms",
        "warm_tokens_per_s", "warm_prompt_tokens_per_s", "warm_ttft_ms", "seconds_per_turn", "tokens_per_turn",
    ]
    e7 = pd.DataFrame([{key: row[key] for key in columns} for row in profile["results"]]).set_index("model")
    print(e7)

    # ## E7: speed against routing quality
    #
    # The 2b and 4b routing runs share the same config, so their exact scores compare (4b-q8_0 wasn't routed: it doesn't fit the card). A faster model that routes worse costs whole turns, because a wrong route means a wrong or empty answer.

    routing = {
        "qwen3.5:4b": e3["Shawn 4b"]["summary"]["llm"],
        "qwen3.5:2b": e3["Shawn 2b (E7)"]["summary"]["llm"],
    }
    invalid = {
        "qwen3.5:2b": sum(row["llm"] == ["invalid"] for row in e3["Shawn 2b (E7)"]["details"]),
        "qwen3.5:4b": sum(row["llm"] == ["invalid"] for row in e3["Shawn 4b"]["details"]),
    }
    print(pd.DataFrame(
        {
            model: {
                "seconds/turn": e7.loc[model, "seconds_per_turn"],
                "decode tok/s": e7.loc[model, "warm_tokens_per_s"],
                "on GPU": e7.loc[model, "on_gpu_share"],
                "routing exact": routing[model]["exact"],
                "routing macro-F1": routing[model]["macro_f1"],
                "empty routes (of 20)": invalid[model],
            }
            for model in ("qwen3.5:2b", "qwen3.5:4b")
        }
    ).T)

    # The same seconds per turn as a chart: one series, so one colour and no legend; the bar for the Q8 model is the one that doesn't fit in VRAM.

    fig, ax = plt.subplots(figsize=(6.0, 2.6))
    models = list(e7.index)
    values = list(e7["seconds_per_turn"])
    bars = ax.barh(models, values, color=SERIES_1, height=0.55)
    for bar, value, share in zip(bars, values, e7["on_gpu_share"], strict=True):
        note = f"{value} s" + ("" if share == 1 else f"  ({round(share * 100)} % on GPU)")
        ax.text(bar.get_width() + 0.3, bar.get_y() + bar.get_height() / 2, note, va="center", color=TEXT, fontsize=9)
    ax.invert_yaxis()
    ax.set_xlim(0, max(values) * 1.45)
    ax.set_xlabel("seconds per demo turn (mean of 5)", color=TEXT_SECONDARY)
    ax.set_title("E7: seconds per turn on a 6 GB laptop GPU", color=TEXT, loc="left")
    ax.tick_params(colors=TEXT_SECONDARY, length=0)
    ax.grid(axis="x", color="#e5e5e5", linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color("#cccccc")
    plt.tight_layout()
    plt.show()

    # ## Story
    #
    # - **Routing (E3).** On 20 test utterances the LLM router and the hybrid tie (0.55 exact) and the free embedding router is 5 points lower (0.50) but about 100 times faster and spends no tokens. With 2 or 3 train examples per route the embedding router is starved, so the hybrid still sends 18 of 20 utterances to the model. In this run no router gets a multi-route utterance exactly right (0 of 4). Nothing here is significant yet: one utterance is 5 points.
    # - **One change later.** Naming the pantry actions in the routing prompt fixed Buzz's empty `pantry_action` (and his wasted tool calls, autopsy A6) without hurting routing: 0.60 exact, about 31 more tokens per call.
    # - **8 Dec.** Showing how substitution questions sound in Woody's routing line moved the LLM router from 0.60 to 0.70 exact, multi-route from 0 of 4 to 2 of 4 and macro-F1 from 0.824 to 0.902, for about 34 more tokens per call. The repeat picked the same specialists on all 20 test utterances, so the router itself is stable at temperature 0, but the gain is still two utterances. The code rule that drops an idle Jules left the test split as it was and moved train from 0.75 to 0.85.
    # - **Lead switch (E9, routing half).** Gus scores within one utterance of Shawn (0.60 against 0.55 exact) at the same cost per call, but the two leads pick a different set of specialists on 4 of the 20 test utterances. So the persona card does change some routes; on this set the changes cancel out in the score. The paired comparison, not the score, is what to rerun on the full 80.
    # - **Lead switch (E9, answer half).** On the 15 ground-truth queries Shawn's routes match the expected ones on 0.60 of them and Gus's on 0.47, with the gold recipe in the evidence on 0.80 for both, the same before and after the A24 fix. Gus answers longer (24.0 against 19.5 words) and spends more tokens (4,679 against 3,897 per turn) at about the same speed. Most route misses add a desk (Madeleine, Buzz, Henry) next to the right one; reading the answers, the real misses are the dal fry water (Woody converts 1 cup, not the recipe's 2.5) and the eggs for the shakshuka (no Jules, so the recipe's 4 eggs are never read). Without the judge this is reading, not a score.
    # - **What the first E9 run caught.** Jules's "That recipe isn't in our files" was false three times: twice a filter had removed the dish (milk in the shakshuka's feta, gluten in the tofu's soy sauce) and once the model gave up next to the recipe. The fix is fixed text from code with the reason from the recipe file; the cards above show it.
    # - **Local cost (E7).** `qwen3.5:4b` Q4_K_M fits the 6 GB card and does a demo turn in about 8 s. The 2b model is faster but routes far worse (0.15 exact, 5 of 20 empty routes), and the Q8 4b model spills a third onto the CPU and is more than twice as slow. That backs the team default: `qwen3.5:4b`.
    # - **Next.** Score the E9 runs with the judge once its key is in `.env` (`python -m eval.e9_leads --score <run>`); rerun E3 and E9 on the full sets after the `eval-v1` freeze; repeat the E7 profile on a teammate's laptop.
