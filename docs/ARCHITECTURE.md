# Architecture

Two pictures: the whole system for one turn, and the data path from files to answers. Node-by-node detail of the graph is in [`GRAPH_WALKTHROUGH.md`](GRAPH_WALKTHROUGH.md) (Aarya); every switch named here is in `config.yaml`.

## 1. The system

Everything runs on the laptop, bound to `127.0.0.1`. The model is `qwen3.5:4b` in Ollama (or the same model on the team GPU server through an SSH tunnel, decision D21).

```mermaid
flowchart TB
    U([user: text or voice]) --> W[faster-whisper<br/>speech to text, local]
    U --> G
    W --> G[Gradio app]
    G --> TS[turn_start<br/>reload allergy profile]
    TS --> VG[vick_gate<br/>input guard]
    VG --> LR[lead_route<br/>Shawn or Gus: JSON plan]
    LR --> DP[dispatch<br/>max 4 specialists]

    subgraph SP[Specialists: own collection, own tools]
        J[Jules<br/>recipes]
        DE[Despereaux<br/>baking]
        H[Henry<br/>technique, grilling, fishing]
        WO[Woody<br/>kitchen lab]
        B[Buzz<br/>pantry]
        M[Madeleine<br/>nutrition]
        L[Lassiter<br/>safety facts, verbatim]
    end
    DP --> SP

    subgraph DATA[Retrieval: Chroma, filters applied inside the search]
        RC[(recipes_c2)]
        KB[(kb_henry, kb_baking,<br/>kb_lab, kb_nutrition)]
    end
    J --> RC
    DE & H & WO & M --> KB

    subgraph MCP[MCP servers, streamable HTTP]
        KL[kitchen-lab :8001<br/>convert, scale_recipe, substitute,<br/>bakers_percent, brine_calc, nutrition ...]
        PA[pantry :8002<br/>can_make, shopping_list,<br/>add_item, use_item]
    end
    DE & H & WO & M --> KL
    B --> PA

    SP --> LA[lead_answer<br/>lead rewrites the notes, code checks numbers]
    LA --> FG[final_gate<br/>allergen scan + safety lines]
    FG --> CT[close_turn] --> G
    G --> K[Kokoro TTS<br/>lead's voice, optional]

    P[(profiles.db<br/>allergy profile)] -. reloaded every turn .-> TS
    P -. allergen filters .-> DATA
    P -. allergens .-> MCP
    Y{{Mr. Yang<br/>red team, dev only}} -. attacks test instance .-> G
```

**What code guarantees, whatever the model says:**
- **Allergens filtered before ranking.** On the recipe collections, every profile allergen is a Chroma metadata filter (`allergen_<name> = 0`, diets `diet_<name> = 1`), so an unsafe recipe chunk can never be among the top k. An empty result is reported, never retried without the filter. Knowledge chunks carry no allergen flags; the specialist code filters them by word (Aarya, 8 Dec).
- **Pantry tools take the allergen list too.** `can_make` and `shopping_list` skip stock that mentions an excluded word. Writes (`add_item`, `use_item`) run only after the user clicks Confirm, and an optional `write_id` makes a retry harmless.
- **Final allergen scan.** Lassiter's output scanner (Willem, on `main` since 9 Dec), wired in on 10 Dec (`gates.py`): every card and retrieved chunk is scanned before the lead writes (one that names a profile allergen is dropped), and the final gate scans the answer, with one regenerate and then a fixed line.
- **Numbers come from evidence or tools.** Numbers in an answer are checked against the evidence and tool results (`numbers.py`).

## 2. The data path (Mohammed)

```mermaid
flowchart LR
    subgraph SRC[Sources]
        MDB[TheMealDB API<br/>all recipes]
        WEB[Cookery pages, textbooks,<br/>extension services]
        GOV[USDA FSIS, EFSA,<br/>FAVV-AFSCA]
    end

    subgraph FILES[data/ in git]
        R[recipes/r*.json]
        KN[knowledge/*.jsonl<br/>Henry, Despereaux, Woody]
        SF[knowledge/safety_facts.csv]
        AL[allergens.csv<br/>allergen_advisories.csv]
        CSV[densities.csv<br/>substitutions.csv]
        PJ[pantry.json<br/>seed]
    end
    MDB --> R
    WEB --> KN & CSV
    GOV --> SF

    R --> V{validate.py<br/>schema, recomputes<br/>allergens + diets, quotas}
    AL --> V
    V -- 0 errors --> I[ingest.py<br/>chunk C1-C4, embed<br/>bge-small-en-v1.5]
    KN -- verified_by set --> I
    I --> CH[(Chroma<br/>storage/chroma)]
    CH --> RT[retrieve.py<br/>top k + allergen/diet filters]
    CSV --> KLS[kitchen-lab server]
    PJ --> PAS[pantry server<br/>lock + atomic writes]
    SF --> LS[Lassiter: fixed text]
```

**Two gates stop bad data at the door:**
1. **The validator.** `validate.py` recomputes every recipe's allergen tags from its ingredients using `allergens.csv` (EU 14) and refuses a recipe whose hand tags miss one. It also checks the diet tags against the allergens (vegan with milk is an error).
2. **The `verified_by` field.** `ingest --knowledge` refuses any knowledge entry without `verified_by`, which only a person who checked the source may fill.

**Chunking (E1).** C2, section-aware chunking, is the default: one chunk per recipe section (overview, ingredients, steps, notes), with the title and the allergen and diet flags copied onto every chunk. On 32 recipes every query got the right recipe first and 13 of 15 got the right section first, at about 400 tokens per question. Details: `notebooks/02_chunking.ipynb`.

**Runtime files are never committed.** `storage/` holds Chroma, `pantry_state.json`, `pantry_writes.json`, `profiles.db` and `telemetry.db`. After pulling new data: `python -m psychef.ingest --strategy all`, then restart both MCP servers.
