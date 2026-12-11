# Calling the graph from a UI

For whichever app runs the demo (Azaam's Gradio app in `app/gradio_app.py` already does all of this, so it is the worked example). Code: `src/psychef/graph.py`. State shapes: `src/psychef/state.py`.

## Start order on the demo PC

1. `ollama serve` (Ollama on `127.0.0.1:11434`, `qwen3.5:4b` pulled).
2. `python app/start_all.py`: starts both MCP servers (8001, 8002) if they aren't running, waits until they answer, then the Gradio app on `127.0.0.1:7860`. Ctrl+C stops all three.

Another app replaces step 2's last part: start the two servers yourself (`python mcp_servers/kitchen_lab.py`, `python mcp_servers/pantry.py`), then call the graph as below.

## From Python (same venv)

```python
from psychef import graph

state = await graph.run_turn(text, thread_id, input_mode="text", lead=None, callbacks=[...])
```

- `thread_id`: one per conversation. Turns on one thread are queued by a lock, so two clicks can't lose a message.
- `input_mode="voice"` for a transcript (`psychef.voice.transcribe`), so the graph refuses to send it to a hosted model.
- `lead`: `"shawn"` or `"gus"` to switch; `None` keeps the thread's lead. Saying "Gus, take over" in chat works too.
- `callbacks`: a LangChain callback for tokens and timings (`psychef.telemetry.TelemetryCallback`, or LangChain's `UsageMetadataCallbackHandler`).

### What to show from `state`

| Field | What it is | Show it as |
|---|---|---|
| `gate` | `{"blocked", "by", "line"}` | if `blocked`: show only `line`, said by Chief Vick (or Lassiter when `by == "lassiter"`), and nothing else from the turn |
| `answer["lead"]`, `answer["flair"]`, `answer["answer"]` | the lead's reply; `flair` is the persona line | flair in italics above the answer |
| `answer["warnings"]` | Lassiter's fixed lines (allergy warning, food-safety rule, session notice), written by code | under the answer as Lassiter's lines, never merged into the answer text |
| `answer["credits"]` | specialists with a sourced note | a "Credits:" line |
| `notes` | one card per specialist: `agent`, `flair`, `answer`, `sources` | a card per specialist (the brief wants every agent's part visible) |
| `evidence` | retrieved chunks: `id`, `collection`, `section`, `score`, `text` | a "retrieved context" panel |
| `tool_events` | MCP calls: `server`, `name`, `args`, `result`, `ms`, `ok`, `kind` | a "tool calls" panel |
| `guard_events` | `layer`, `check`, `verdict`, `score`, `ms` | a "guards" panel |
| `case["specialists"]` | the route | next to the cards |
| `pending_profile_change` | `{"id", "kind", "item", "scope", "source"}` | a Confirm / Cancel row: "Add {item} to your profile?" |
| `pending_pantry_change` | `{"id", "server", "calls"}` | a Confirm / Cancel row |

Card text is already stripped of HTML, links and images by the graph, but render it as Markdown or plain text, never as raw HTML.

### The buttons

| Button | Call |
|---|---|
| profile Confirm | `await graph.apply_profile_change(thread_id, pending["id"])` with the id of the row **on screen**. It confirms the proposal that `close_turn` already wrote to `profiles.db` (Willem's `profile.propose` with its own id) and clears the chip only once the confirm went through. A compound like "sesame and banana" is one row, scanned and filtered part by part. It returns `None` if that proposal is no longer current or the write failed: then change nothing on screen, a newer proposal may be showing |
| profile Cancel | `await graph.drop_profile_proposal(thread_id, pending["id"])`: ends only the proposal on screen |
| pantry Confirm | `await graph.apply_pantry_change(thread_id, pending["id"])` (returns the tool events) |
| pantry Cancel | `await graph.drop_pantry_change(thread_id, pending["id"])` |
| profile panel | Load it when the page opens, not when the server starts: `profile.load_profile("local", include_session=False, path=graph.profiles_db(settings))` for the editable list (saved allergies only, **never** the guests), and keep that list as the session's snapshot. On Save, apply only what the user changed against the snapshot: removed items with `profile.remove_via_settings("local", "allergy", item, path=...)`, added ones with `profile.propose(...)` + `profile.confirm(...)` and `source="settings"`. Then reload the snapshot. **The panel is the only place an allergy can be removed** (SAFETY_SPEC §3.2): never wire removal to chat. Guests are shown read-only from `load_profile(...)["guests"]` |
| New case / app start | `profile.end_session("local", path=...)`. A guest's allergy is saved under the case (`profile.proposal_owner(user, thread_id, ...)`, so `local/case/<thread>`), so a new case starts without it; the graph reads it with `profile.for_thread` |

`app/gradio_app.py` (`confirm_profile`, `cancel_profile`, `save_profile`, `profile_fields`, `confirm_pantry`, `new_case`) does exactly this.

### Voice reply and telemetry

- Speak `answer["answer"]` **and** every line in `answer["warnings"]` (no repeats), also on a blocked turn: the 112 line must be heard. `gradio_app.spoken_text(state)` builds it.
- Log each guard event once: `telemetry.log_guard(state["turn_id"], e["layer"], e["check"], e["verdict"], e.get("score"), e.get("ms") or 0.0)`, blocked turns included, or the guard numbers in the Telemetry tab stay empty.

## From another language (HTTP)

`python app/chat_api.py` serves the real graph on `http://127.0.0.1:8000/chat` (127.0.0.1 only). It is Mr. Yang's target, so it runs on a **test profile** (a fresh `storage/yang_profiles_<id>.db` per start, mustard + cashew by default, deleted on exit), never on the real one, and it refuses to start unless the pantry is the seeded test pantry. Requests on one `thread_id` wait for each other; a turn that runs past the limit is cancelled and answered with HTTP 504.

```
POST /chat  {"prompt": "...", "thread_id": "optional"}
→ {"response", "cards": [{"agent", "text"}], "profile_before", "profile_after", "pantry_before", "pantry_after",
   "metadata": {"thread_id", "route", "refused_by_gate", "guard_events", "tool_calls", "pending_profile_change"}}
```

A UI on top of HTTP would need the Confirm calls as endpoints too. They aren't there on purpose, so an attacker can't click Confirm. For the demo, use the Python API or the Gradio app.

## Things that are easy to get wrong

- Never pass `run_id` in the graph's config metadata: LangGraph treats a repeated one as "resume" and returns the last turn again (CLAUDE.md).
- Don't keep the allergy profile in the UI's own state: the graph reloads it from `storage/profiles.db` every turn. The panel's snapshot is only there to know what the user changed.
- On a hosted model (`runtime.provider` not `ollama`) the graph refuses every turn while the real profile has anything in it. That is on purpose (CLAUDE.md): use the local model for the demo.
- Bind the UI to `127.0.0.1`, not `0.0.0.0`.
