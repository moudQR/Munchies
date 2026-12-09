# Pantry safety block, Tue 8 Dec

Mohammed (with Claude Code), branch `mohammed/recipe-validator`. Checked: `ruff check src tests mcp_servers eval` clean, `pytest -q` **357 passed** (11 new pantry tests).

Fixes the open pantry items from `docs/reports/2026-12-06_status.md` §9 (#2, #3, #4) and `docs/reports/2026-12-06_ahead.md` (Mohammed #1, #2, #5, #6). Also committed earlier today: the E1 rerun on the same 15 repo queries as E2 (`eval/runs/20261208_1630_e1_chunking_15q`).

## State before this block (checked in the code, not from old lists)
| Item | Before | Now |
|---|---|---|
| "peanut butter covers butter" | fixed 7 Dec (007393c) | — |
| ingest refuses zero recipes | fixed 7 Dec | — |
| `can_make` quantities | only checked that an item exists | **fixed** |
| `can_make` diet + exclusions before the top-5 cut | Aarya filtered the server's top 5 | **fixed** (server side) |
| `shopping_list` unit groups | 750 ml + 0.75 l of milk each used the same 1 l | **fixed** |
| pantry writes: lock + atomic | in-place write, no lock | **fixed** |
| write id against double apply | none | **fixed** (server side) |
| alias skips an excluded ingredient | EU-14 check only | **fixed** |
| filter keys on `collection_prefix`, E1 tag names, `title`/`servings` | open | next block |

## What changed and how it works

**1. Atomic writes (`pantry.write_json`).** The JSON goes to `state.json.tmp` next to the real file, then `os.replace` swaps it in. On one disk `os.replace` is a single step, so a crash leaves either the old file or the new one, never half a file.

**2. One lock in the server (`mcp_servers/pantry.py`, `LOCK`).** FastMCP runs sync tools in worker threads, so two confirmed changes from two sessions can run at once. Every load → change → save (`write`) and every read (`stock_now`) holds one `threading.Lock`.
- Reads take it too because Windows refuses to replace a file another thread has open.
- Proof: with the lock swapped for a no-op, 20 parallel "add an egg" calls crashed with `PermissionError [WinError 32]` and lost eggs. With the lock: 26 eggs every time (`test_parallel_writes_lose_nothing`).

**3. Write ids (`write_id` on `add_item` / `use_item`).** The server remembers the last `mcp.write_ids_kept` (50) ids with the change and its result, in `paths.pantry_writes` (`storage/pantry_writes.json`).
- The same id again returns the first result with `already_applied: true`, and nothing changes.
- The same id for a *different* change is refused loudly (`ToolError`), because it means a bug on the caller's side.
- The id is optional, so today's calls still work.

**4. Quantities, one helper for both tools.**
- `needed_amounts` merges each ingredient into unit families: 750 ml + 0.75 l = 1500 ml.
- `compare_with_stock` then uses each stock item **once** across its groups, tracking what's left.
- Units it can't convert (2 pieces of milk vs 1000 ml) become `check` ("check by hand") and use up no stock.
- `can_make` now returns `missing`, `short` (`need` / `have` / `unit`), `check` and `have`, ranked by missing + short first.
- `shopping_list` also returns `servings` (Aarya's optional ask #4).

**5. `can_make` filters before ranking and the limit.** New optional arguments:
- `diet`: every diet must hold; unknown diets are refused.
- `exclude_recipe_ids`.
- `exclude_ingredients`: also non-EU-14 words such as "banana". A recipe naming one in its title or ingredients is dropped, and a stock item whose name contains one is never used as a match.

The word check is broad on purpose ("bananas" also matches "banana chips"): this is a filter the user asked for, so an extra skip is fine and a missed one is not.

## Decisions (Mohammed picked the recommended option)
- **In-process `threading.Lock` + `os.replace`**, not the `filelock` package. Only the pantry server writes the live file, and it's one process; no new dependency the day before the freeze. *Limit:* a second process writing `pantry_state.json` (e.g. a script) isn't covered.
- **Write ids stored in a file** (last 50), not in memory, so a server restart doesn't forget them. *Limit:* the stock is saved before the id. A crash exactly between the two lets a retry apply once more, which is far rarer than the lost-reply case it fixes.

## What went wrong on the way
- First version used `[]` as the default for the new list arguments, which needs a lint exception. Changed to `None` + `or []`.
- The converter refuses a quantity of 0, so "stock used up" is handled before converting (otherwise an empty stock would show as "check by hand").

## Open items per teammate
**Aarya** (`specialists.py`, `personas.py`; not changed here, per team rule):
1. `can_make_text` reads only `missing`, so a recipe that's **short** (1 ml of milk for 300 ml) is listed under "Every ingredient is in the pantry". Use `short` and `check`; the "amounts not checked" wording can go once it does.
2. Pass `diet`, `exclude_recipe_ids` and `exclude_ingredients` to `can_make` (like `allergens` in `call_tool`). Your top-5 filter can stay as a second check.
3. Send a `write_id` (e.g. the proposal id) with every confirmed `add_item` / `use_item`, the same id when the user clicks again.
4. Results now carry `already_applied`; say "that was already done" instead of applying text twice.

**Mohammed** (next blocks): `collection_prefix` in `retrieve.build_filters`, E1 tag/section names (`notes`, `multi_chunk`), `title` in `retrieve` results, recipes 20 → 30+, Henry's sources, notebook `02_chunking`.
