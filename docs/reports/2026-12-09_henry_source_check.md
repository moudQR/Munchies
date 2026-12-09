# Henry's 51 entries: source check (grill-001–022, tech-001–029)

Date: 2026-12-09. Checker: Mohammed (fills `verified_by`). Drafts: Aarya (AI-drafted, `bb2596d`).
Method: an AI web reader read each source page and compared it with the entry, number by number and sentence by sentence. Two PDFs it couldn't read (tech-006, tech-019) were read directly. The fixes were applied to `data/knowledge/henry.jsonl` with an exact-match script (each phrase had to occur exactly once). **This helps Mohammed check; it doesn't replace his check.** `verified_by` stays empty until he has opened each source himself.

## Result

| Verdict | Entries |
|---|---|
| OK as drafted | grill 001, 008, 009, 011, 016; tech 006, 011, 014, 016, 018, 019, 020, 022, 023, 024, 026, 027, 028 |
| Wording fixed (31 entries, 54 edits) | grill 002–007, 010, 012–014, 017–022; tech 001–005, 007–010, 012, 013, 015, 021, 025, 029 |
| **Check by hand before `verified_by`** | grill-015 (reader got only a summary: safflower vs sesame, and mango, citrus, asparagus, tomato, aubergine and courgette are not in it); tech-017 (fish 30–45 min and vegetable stock 45 min come from the cut-off end of the page); tech-002 (julienne, dice, mince and mise en place also from the cut-off end) |

**Every number matched its source, and every metric conversion is right.** All problems were in sentences, not numbers. Two notes on numbers:
- tech-014: 375/500/750 g of roux is the textbook's own metric rounding of 12 oz / 1 lb / 24 oz, not ours.
- tech-009: 241 °C is the page's "olive oil" row; calling it the refined (pure) oil is our reading of the page's own description.

## What was wrong, by kind

| Kind | Entries | Example |
|---|---|---|
| **Wrong attribution** (worst) | grill-007, grill-005, tech-003 | "ATK found salmon tastes the same on gas" was one author's experience; tech-003 is J. Kenji López-Alt's own experiment, not "ATK's tests" |
| Our conversion presented as the source's | grill-021 | "Texas A&M gives 85–91 °C": the page gives only 185–195 °F |
| Safety distance rounded down | grill-019 | "at least 3 m" vs the source's 10 ft (3.05 m) → "at least 10 ft (about 3 m)" |
| A claim the page doesn't make | grill-018, tech-007, tech-029, tech-009 | "because dark meat…", "if stew is tough, cook it longer", "for sticky rice leave it unwashed", "sunflower" |
| Wrong detail | tech-012, tech-013, tech-029 | the egg-shaking trick uses half the ice-bath water; soft-cooked eggs are cooked *in* the water, not steamed; the sieve rinse is for whole-grain rice |
| Upper limit read as a recommendation | tech-029, grill-013 | "5–10 minutes is plenty" vs "shouldn't be more than 5 to 10"; "usually 4–6" vs "anywhere from 4 to 6" |
| Small overstatement | the rest | "always", "mainly", "safer and more accurate", "in one movement", "loosely" |

## Why it matters
Specialists may state facts only from evidence (PERSONAS.md §1). A sentence in the evidence that says more than its source is a hallucination that Ragas faithfulness can't catch: the answer is faithful to the chunk, and the chunk is unfaithful to the source. The wrong attributions are the most visible in a demo: Henry would say "America's Test Kitchen tested this" when they didn't.

## Decision log
- **Fixed the text instead of only listing it** (option A). The drafts are Aarya's data, not her code; the PR notes every change for her. Reason: she is busy with the final run before the 11 Dec deadline, and the checker has to read every sentence anyway.
- **Did not touch grill-015**: the reader saw only a summary of that page, and fixing from a summary would be guessing.
