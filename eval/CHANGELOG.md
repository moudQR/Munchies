# Eval set changelog

The suites are frozen at git tag `eval-v1`. After that, a query changes only to fix a mistake, and every change is listed here with its reason; old runs are re-scored.

| Date | File | Query id | Change | Reason | Who |
|---|---|---|---|---|---|
| 2026-12-09 | config.yaml (`eval.abstain_phrases`) | u_az01, u_az02 | Added "has no recipe" and "isn't in there" | Scorer fix, no query changed: both answers declined correctly but the phrase list missed the wording, so abstention read 3/5 instead of 5/5 | Azaam |
