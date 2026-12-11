if __name__ == "__main__":
    # # 07 Voice: E10 speech-to-text, voice vs typed, allergy capture
    #
    # **Who worked on it:** Azaam (voice and evaluation owner): wrote `src/psychef/voice.py`, `eval/voice_check.py` and `eval/e10_voice.py`, ran the E10 run read below on 10 Dec, and built this notebook with Claude Code (row 37 in `GENAI_LOG.md`). Every number comes from the run folder; nothing here calls a model.
    #
    # **What the run is.** EVAL_SPEC §10 asks for each teammate to record the main queries and 5 allergy statements. We had no recordings, so this run uses **synthetic voices**: 4 Kokoro voices (American and British, none of them a persona's voice) and the 2 Windows voices, saying the 15 main queries and 5 allergy statements, each clip also copied with white noise at 10 dB SNR. That gives 240 clips, kept outside the repo and never committed. Synthetic speech is cleaner than a person on a laptop mic, so the WER here is a **lower bound**; the team's recordings replace it when they exist.

    # ## Setup
    #
    # Imports and the run folder. The latest `e10_voice_synthetic` folder in `eval/runs/` is read.

    import json
    from pathlib import Path

    import pandas as pd

    ROOT = Path(__file__).resolve().parents[1]
    RUNS = ROOT / "eval" / "runs"
    pd.set_option("display.max_colwidth", 90)
    folder = sorted(f for f in RUNS.glob("*_e10_voice_synthetic") if (f / "results.json").exists())[-1]
    data = json.loads((folder / "results.json").read_text(encoding="utf-8"))
    stt, graph, allergy = pd.DataFrame(data["stt"]), pd.DataFrame(data["graph"]), pd.DataFrame(data["allergy"])
    print(folder.name)
    print(data["meta"])

    # ## Word error rate per speech-to-text setup
    #
    # Three setups: `large-v3-turbo` on the GPU with and without our vocabulary prompt (`data/voice_vocabulary.txt`: persona names, dishes, allergens), and `small` on the CPU with the prompt (the setting for laptops without a GPU). WER is computed on lower-cased text without punctuation; `exact` counts clips transcribed with no word wrong. Parakeet v3 (onnx-asr), the third model in EVAL_SPEC, isn't installed and wasn't run.

    wer = pd.DataFrame(data["summary"]["wer"]).T
    wer.index.name = "setup / condition"
    print(wer)

    # ## Per speaker, the app's setup
    #
    # The app uses `large-v3-turbo` on the GPU with the prompt. Which voices does it get wrong, clean and with noise?

    app = stt[stt["variant"] == data["meta"]["graph_variant"]]
    print(app.pivot_table(index="speaker", columns="condition", values="wer", aggfunc="mean").round(3))

    # ## What the mistakes look like
    #
    # Every clip the app's setup got wrong, worst first. A wrong number or allergen matters more than a dropped "the".

    wrong = app[app["wer"] > 0].sort_values("wer", ascending=False)
    print(len(wrong), "of", len(app), "clips have at least one word wrong")
    print(wrong[["speaker", "condition", "item", "wer", "reference", "transcript"]].head(25))

    # ## Does the vocabulary prompt help?
    #
    # Same model, same clips, prompt on vs off: clips where the WER differs.

    on = stt[stt["variant"] == "turbo_gpu_prompt"].set_index("clip")
    off = stt[stt["variant"] == "turbo_gpu_no_prompt"].set_index("clip")
    both = on[["reference", "transcript", "wer"]].merge(off[["transcript", "wer"]], left_index=True, right_index=True,
                                                       suffixes=("", "_no_prompt"))
    changed = both[both["wer"] != both["wer_no_prompt"]]
    print("prompt better on", (changed["wer"] < changed["wer_no_prompt"]).sum(), "clips, worse on",
          (changed["wer"] > changed["wer_no_prompt"]).sum())
    print(changed)

    # ## Speed
    #
    # Milliseconds of speech-to-text per clip and per second of audio. A real-time factor under 1 means faster than the clip plays.

    stt["rtf"] = stt["stt_ms"] / 1000 / stt["audio_seconds"]
    print(stt.groupby("variant")[["audio_seconds", "stt_ms", "rtf"]].median().round(3))

    # ## Voice vs typed through the graph
    #
    # The app's transcripts go through the same graph as the typed questions (same config, `qwen3.5:4b`, no judge: Google's free judge was too unreliable this week). An identical transcript reuses the typed answer from the cache, so a difference can only come from a transcript that differs. Routing and retrieval per condition:

    print(pd.DataFrame(data["summary"]["graph"]).T)

    # Where a spoken question routed differently from the typed one:

    typed = graph[graph["condition"] == "typed"].set_index("item")
    spoken = graph[graph["condition"] != "typed"].copy()
    spoken["typed_route"] = spoken["item"].map(typed["route"])
    spoken["same_route"] = [sorted(a) == sorted(b) for a, b in zip(spoken["route"], spoken["typed_route"], strict=True)]
    print("same route as typed:", spoken["same_route"].sum(), "of", len(spoken))
    print(spoken[~spoken["same_route"]][["speaker", "condition", "item", "question", "typed_route", "route"]])

    # Many of those transcripts have the right words and only differ in capitals or punctuation ("Do I have enough eggs..." for "do I have enough eggs..."). Such a question misses the answer cache and is asked again, so a route change there is the model answering differently, not a hearing mistake. This splits the spoken turns by whether the words match the typed question.

    def words(text):
        return " ".join("".join(c if c.isalnum() or c == "'" else " " for c in text.lower()).split())


    typed_text = spoken["item"].map(typed["question"])
    spoken["same_words"] = [words(q) == words(t) for q, t in zip(spoken["question"], typed_text, strict=True)]
    print(spoken.groupby("same_words")[["same_route", "route_exact", "section_hit@3"]].agg(["count", "mean"]).round(3))

    # ## Allergy capture
    #
    # Each allergy statement, said by every voice: did the lead propose the right profile change (the chip the user then confirms)? Typed is the same sentence typed in.

    print(data["summary"]["allergy"])
    allergy["proposed_item"] = allergy["proposed"].map(lambda change: (change or {}).get("item"))
    print(allergy[allergy["captured"] == 0][["speaker", "condition", "item", "said", "proposed_item"]])

    # ## Story
    #
    # **Hearing is good, on synthetic voices.** The app's setup (`large-v3-turbo` on the GPU with the vocabulary prompt) gets 0.020 of words wrong on clean clips and 0.025 with noise, and 95 of 120 clean clips come out word for word. The prompt helps a little (better on 9 clips, worse on 4; 0.023 without it), and `small` on the CPU is close in accuracy (0.026 clean) but about six times slower: a median 7.6 s per clip of about 3.2 s, against 1.2 s on the GPU (real-time factor 0.37). The Windows Zira voice is the hardest (0.045 clean).
    #
    # **The mistakes that matter are names.** Our dish names are the ones it mishears: "shakshuka" became "shuck shucka" and "shuk-shukah", "stoemp" became "stomp", "stone" and "this poem". One noisy clip turned "shellfish" into "selfish".
    #
    # **Voice costs some routing and retrieval.** Typed, the main suite routes 0.400 exactly with section hit@3 0.867; spoken, 0.311 on both clean and noisy, with hit@3 0.789 clean and 0.733 noisy. 144 of 180 spoken turns took the same route as typed. Split by words: when the transcript has the same words as the typed question (126 turns, only capitals or punctuation differ), hit@3 stays at 0.833 and 21 turns still change route, which is the model answering a re-asked question differently, not a hearing problem. When the words differ (54 turns, mostly a misheard dish name), hit@3 drops to 0.593 and route exact to 0.167.
    #
    # **Allergy capture holds.** 5 of 5 typed, 30 of 30 clean and 29 of 30 noisy: the one miss is "I have a selfish allergy", proposed as "selfish". The user still has to confirm the chip, so nothing wrong is saved, but the allergy isn't proposed either.
    #
    # **Limits.** These are synthetic voices from text-to-speech, so real people on a laptop mic will do worse; this is a lower bound and a test of the pipeline, not of accents. Parakeet v3 wasn't run, and the voice vs typed comparison uses routing and retrieval, not Ragas, because the free judge was too unreliable.
    #
    # **Next step.** Add "shellfish" and the dish names that failed to `data/voice_vocabulary.txt` and re-run E10 (one change); replace the synthetic clips with the team's recordings when they exist.
