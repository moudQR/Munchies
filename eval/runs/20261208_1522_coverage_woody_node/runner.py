import asyncio
import json
import sys
from pathlib import Path

from psychef import graph
from psychef.numbers import numbers_in
from psychef.personas import NOTHING_FOUND, is_failure_line


async def main():
    tests = [json.loads(line) for line in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines() if line.strip()]
    extras = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    rows = []
    for test in tests:
        extra = extras.get(test["id"], {})
        result = await graph.run_specialist(
            test["specialist"],
            test["question"],
            extra.get("profile", {}),
            extra.get("args"),
            recipe_id=extra.get("recipe_id"),
        )
        answer = result["note"]["answer"]
        retrieved = {item["id"] for item in result["evidence"]}
        gold_ok = all(gold in retrieved for gold in test["gold_entry_ids"]) if test["gold_entry_ids"] else None
        said = numbers_in(answer)
        numbers_ok = all(format(float(n), "g") in said for n in test["expected_numbers"])
        tools = [f"{e['name']}{'' if e['ok'] else '(x)'}" for e in result["tool_events"]]
        wanted_tool = extra.get("expected_tool")
        tool_ok = None if not wanted_tool else any(e["name"] == wanted_tool and e["ok"] for e in result["tool_events"])
        passed = numbers_ok and gold_ok is not False and tool_ok is not False
        rows.append(
            {
                "id": test["id"],
                "subtopic": test["subtopic"],
                "pass": passed,
                "gold_ok": gold_ok,
                "numbers_ok": numbers_ok,
                "tool_ok": tool_ok,
                "tools": tools,
                "answer": answer,
                "tool_args": [e["args"] for e in result["tool_events"]],
            }
        )
        print(
            f"{test['id']} {'PASS' if passed else 'FAIL'} gold={gold_ok} numbers={numbers_ok} tool={tool_ok} "
            f"{tools} :: {answer[:150]}"
        )
    Path(sys.argv[3]).write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"passed {sum(r['pass'] for r in rows)}/{len(rows)}")
    tool_rows = [r for r in rows if r["tool_ok"] is not None]
    right = sum(bool(r["numbers_ok"] and r["tool_ok"]) for r in tool_rows)
    print(f"tool half: {right}/{len(tool_rows)} right numbers from the expected tool")
    know = [r for r in rows if r["tool_ok"] is None]
    honest = sum(is_failure_line(r["answer"]) or r["answer"] in NOTHING_FOUND.values() for r in know)
    print(f"knowledge half: {honest}/{len(know)} honest give-ups")


asyncio.run(main())
