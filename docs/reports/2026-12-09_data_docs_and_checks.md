# Data section, architecture diagram, data and licence check, Azaam's runner: Wed 9 Dec

Mohammed (with Claude Code), branch `mohammed/recipe-validator`. Schedule items: Thu 10 (architecture diagram, data section) and Fri 11 (final check of the data folder and licences), done early. Data is not part of the noon freeze.

## 1. Recipe ID collision (fixed)
Azaam's branch (`f519565`, 9 Dec 09:18) already holds his own r021–r030, 10 different recipes. Mohammed's r021–r032 would have overwritten them file by file on merge.
- **Done:** Mohammed's eleven are renumbered to **r041–r051**, outside Azaam's (r021–r030) and Willem's (r031–r040) blocks. His Fettuccine Alfredo was dropped because it was the same TheMealDB meal (53064) as Azaam's r026. No query referenced the old IDs.
- **Checked:** `git merge-tree` with Azaam's branch gives **41 recipes and no recipe conflicts**. Only `GENAI_LOG.md` and `data/CURATION_LOG.md` conflict, because both sides appended rows at the end; keep both sides.
- **Alternatives:** (a) ask Azaam to renumber his: but his run folders already use his IDs; (b) r033–r043: but that collides with Willem's block if he fills it.

## 2. Azaam's eval runner (`eval/run.py`): why "it doesn't work"
Reproduced on his branch in a separate worktree (no change to his code):
1. **Tests pass** (353), and `--help` works.
2. **Without the recipe index and the two MCP servers it doesn't stop.** It writes a full run folder of zeros, and the answers say "my files (recipes_c2) aren't indexed yet" and "the kitchen_lab server isn't answering".
3. **The real bug: it caches failed answers.** After building the index and starting both servers, question 1 came back with the same 43.45 s and the same "not indexed" answer. The cache key is (config hash, question), and the failed answer had been stored. With `eval/cache/answers` deleted, the same question retrieved the right recipe (MRR 1.0) and Jules answered 300 ml, which is right.

**Workaround today:** `python -m psychef.ingest --strategy all`, start both MCP servers, delete `eval/cache/answers`, then run.
**For Azaam (his module, not changed):** don't cache an answer whose `tool_events` has `ok: false` or whose note is a "not indexed" / "server not answering" line. Also add a preflight that stops the run when the collection is empty or a server is down (fail loudly).
**Side finding for Aarya:** in that run Woody was routed too and claimed 600 ml (a scaled amount nobody asked for), so the lead reported a conflict. Expected route: Jules only.
**Not done:** the judge part. There is no `GOOGLE_API_KEY` in this laptop's `.env`; Azaam has the key.

## 3. Architecture diagram and data section
- `docs/ARCHITECTURE.md`: two Mermaid diagrams. The first is the whole system for one turn (UI, graph nodes, specialists, Chroma collections, MCP servers, profile, guards, Mr. Yang). The second is the data path (sources → `data/` → `validate.py` → `ingest.py` → Chroma → `retrieve.py`; CSVs → kitchen-lab; `pantry.json` → pantry server; `safety_facts.csv` → Lassiter). Aarya's node-level diagram stays in `GRAPH_WALKTHROUGH.md` and is linked, not copied.
- Every claim was checked against the code: filter keys `allergen_<name> = 0` / `diet_<name> = 1` only on recipe collections; Lassiter's scanner is on `main` since Willem's `8bf9e75`.
- **Not checked:** how the diagrams render. The Mermaid CLI needs a package download, which was blocked here. Look at the file on GitHub after the push.
- README: a new **Data** section with a table (file, rows, source, terms, check status) and the two gates.

## 4. Data folder and licence check
- **Clean:** no tracked `storage/`, cache, `.env`, audio or model files; 45 files, 345 KB; no e-mail addresses or API keys in `data/`; validator 0 errors.

**Licences:**

| Source | Terms found (9 Dec) | What it means for us |
|---|---|---|
| TheMealDB | Terms of use: "You can scrape, copy and modify any content returned from the API, as long as you use the official end points." Test key "1" for development or educational use; publishing an app needs a paid key. Third-party content needs the owner's permission | We used the API, not the website, and the project is educational and not published as an app. The recipes come from other publishers originally, so we keep ingredient lists (facts) and retype the steps in our own words, crediting the original in `source.note` |
| LibreTexts (Culinary Foundations; Flavors of the Saucier) | CC BY-NC-SA 4.0 | 7 Henry entries are adaptations: credit the authors, non-commercial, share under the same licence. Our code licence must not cover them |
| America's Test Kitchen, Weber, extension services, Texas A&M | copyright, no open licence | Only facts, paraphrased and attributed per entry; no text copied |
| USDA FSIS, EFSA, FAVV-AFSCA | public-sector guidance | Quoted as fixed text with source and date |
| King Arthur, BBC Good Food | copyright | Only facts (weights, swaps), our wording |

**Open for the team:**
- **No `LICENSE` file**, and the repo is public. Pick one for the code and exclude `data/knowledge/`.
- Despereaux and Woody entries have no URLs yet. The verifier adds them when checking.
