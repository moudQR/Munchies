import json
import socket
import uuid
from urllib.parse import urlparse

import gradio as gr
import pandas as pd

from psychef import profile, telemetry
from psychef.config import load_config
from psychef.recipe import EU14
from psychef.voice import VoiceTooLong, speak, transcribe

CONFIG = load_config()

if CONFIG["ui"]["use_stub_graph"]:
    from psychef.stub_graph import run_turn
else:
    from psychef.graph import run_turn

PERSONAS = {
    "shawn": ("Shawn", "lead", "#E69F00"),
    "gus": ("Gus", "lead", "#0072B2"),
    "jules": ("Jules", "recipes", "#CC79A7"),
    "despereaux": ("Despereaux", "baking & pastry", "#882255"),
    "henry": ("Henry", "technique, grilling, fishing", "#117733"),
    "woody": ("Woody", "kitchen lab", "#999933"),
    "buzz": ("Buzz", "pantry", "#88CCEE"),
    "madeleine": ("Madeleine", "nutrition & profile", "#44AA99"),
    "vick": ("Chief Vick", "guard", "#332288"),
    "lassiter": ("Lassiter", "food safety", "#D55E00"),
}
RUNTIME_DOWN = "The local model isn't answering. Check that Ollama is running, then try again."


def port_open(url):
    parsed = urlparse(url)
    try:
        with socket.create_connection((parsed.hostname, parsed.port), timeout=0.3):
            return True
    except OSError:
        return False


def status_markdown():
    lights = {
        "Model runtime (Ollama)": port_open(CONFIG["runtime"]["ollama_url"]),
        "kitchen-lab MCP": port_open(CONFIG["mcp"]["kitchen_lab_url"]),
        "pantry MCP": port_open(CONFIG["mcp"]["pantry_url"]),
    }
    lines = [f"{'🟢' if up else '🔴'} {name}" for name, up in lights.items()]
    if CONFIG["ui"]["use_stub_graph"]:
        lines.append("🟡 Graph: stub (placeholder answers)")
    return "\n\n".join(lines)


def card_title(agent):
    name, domain, _ = PERSONAS.get(agent, (agent.title(), "", ""))
    return f"{name} · {domain}" if domain else name


def lead_message(result):
    gate = result.get("gate") or {}
    if gate.get("blocked"):
        return gate["line"]
    answer = result["answer"]
    parts = [f"*{answer['flair']}*" if answer.get("flair") else "", answer["answer"]]
    if answer.get("credits"):
        parts.append(f"_{answer['credits']}_")
    return "\n\n".join(p for p in parts if p)


def card_message(note):
    body = note["answer"]
    if note.get("sources"):
        body += "\n\nSources: " + ", ".join(f"`{s}`" for s in note["sources"])
    return {"role": "assistant", "content": body, "metadata": {"title": card_title(note["agent"]), "status": "done"}}


def evidence_table(result):
    rows = [
        {k: e.get(k) for k in ("collection", "id", "section", "score", "rerank_score")} | {"text": e["text"][:200]}
        for e in result.get("evidence", [])
    ]
    return pd.DataFrame(rows, columns=["collection", "id", "section", "score", "rerank_score", "text"])


def tool_table(result):
    rows = [
        {
            "server": t["server"],
            "kind": t["kind"],
            "name": t["name"],
            "args": json.dumps(t["args"]),
            "result": json.dumps(t["result"])[:200],
            "ms": t["ms"],
            "ok": t["ok"],
        }
        for t in result.get("tool_events", [])
    ]
    return pd.DataFrame(rows, columns=["server", "kind", "name", "args", "result", "ms", "ok"])


def guard_table(result):
    rows = [{k: g.get(k) for k in ("layer", "check", "verdict", "score")} for g in result.get("guard_events", [])]
    return pd.DataFrame(rows, columns=["layer", "check", "verdict", "score"])


def telemetry_tables(turn_id, thread_id):
    summary = telemetry.turn_summary(turn_id, CONFIG) if turn_id else {}
    calls = pd.DataFrame(summary.get("llm_calls", []))
    keep = ["node", "persona", "model", "prompt_tokens", "completion_tokens", "ttft_ms", "tokens_per_s", "wall_ms"]
    calls = calls[[c for c in keep if c in calls.columns]] if not calls.empty else pd.DataFrame(columns=keep)
    voice = pd.DataFrame(summary.get("voice", []))
    vkeep = ["direction", "model", "audio_seconds", "ms", "real_time_factor"]
    voice = voice[[c for c in vkeep if c in voice.columns]] if not voice.empty else pd.DataFrame(columns=vkeep)
    conn = telemetry.connect(CONFIG)
    totals = conn.execute(
        "SELECT COUNT(*), COALESCE(SUM(total_tokens), 0), COALESCE(AVG(total_ms), 0) FROM turns WHERE thread_id = ?",
        (thread_id,),
    ).fetchone()
    conn.close()
    session = (
        f"**This session:** {totals[0]} turns logged, {totals[1]} tokens, {totals[2] / 1000:.1f} s per turn on average"
    )
    return calls, voice, session


async def respond(text, audio_path, history, lead, voice_reply, thread_id):
    history = list(history or [])
    text = (text or "").strip()
    input_mode = "text"
    stt_stats = None
    if audio_path:
        try:
            stt_stats = transcribe(audio_path, CONFIG)
        except VoiceTooLong as error:
            gr.Warning(str(error))
            return skip_update(history, lead)
        text = stt_stats["text"]
        input_mode = "voice"
    if not text:
        return skip_update(history, lead)
    if len(text) > CONFIG["limits"]["max_input_chars"]:
        gr.Warning(f"Messages can be at most {CONFIG['limits']['max_input_chars']} characters.")
        return skip_update(history, lead)

    history.append({"role": "user", "content": f"🎙 {text}" if input_mode == "voice" else text})
    try:
        result = await run_turn(text, thread_id, input_mode=input_mode, lead=lead)
    except Exception as error:
        history.append({"role": "assistant", "content": RUNTIME_DOWN})
        print("run_turn failed:", repr(error))
        return skip_update(history, lead)

    turn_id = result["turn_id"]
    if stt_stats:
        telemetry.log_voice(turn_id, stt_stats, CONFIG)
    new_lead = result.get("lead", lead)
    history.append({"role": "assistant", "content": lead_message(result)})
    for note in result.get("notes", []):
        history.append(card_message(note))

    reply_audio = None
    if voice_reply and CONFIG["voice"]["tts"] and not (result.get("gate") or {}).get("blocked"):
        try:
            reply_audio, tts_stats = speak(result["answer"]["answer"], new_lead, CONFIG)
            telemetry.log_voice(turn_id, tts_stats, CONFIG)
        except Exception as error:
            print("TTS failed:", repr(error))

    pending = result.get("pending_profile_change")
    calls, voice, session = telemetry_tables(turn_id, thread_id)
    cards = [(card_title(n["agent"]), i) for i, n in enumerate(result.get("notes", []))]
    return (
        history,
        "",
        None,
        new_lead,
        reply_audio,
        result.get("case", {}),
        evidence_table(result),
        tool_table(result),
        guard_table(result),
        calls,
        voice,
        session,
        gr.update(visible=pending is not None),
        confirm_text(pending),
        result.get("profile_proposal_id"),
        gr.update(choices=cards, value=None),
        result.get("notes", []),
    )


def skip_update(history, lead):
    return (history, gr.update(), None, lead) + (gr.update(),) * 13


def confirm_text(pending):
    if not pending:
        return ""
    change = f"{pending['action']} {pending['kind']}: {pending['item']}"
    scope = pending["scope"].replace("_", " ")
    return f"Madeleine proposes: **{change}** ({scope}). Nothing changes until you click Confirm."


def settings_allergies():
    items = profile.load_profile("local", include_session=False)["allergies"]
    return gr.update(choices=list(dict.fromkeys([*EU14, *items])), value=items)


def edit_allergy(event: gr.SelectData):
    item = event.value
    if event.selected:
        pid = profile.propose("local", "allergy", item, source="settings", who="settings")
        if pid:
            profile.confirm("local", pid)
    else:
        profile.remove_via_settings("local", "allergy", item)
    return settings_allergies()


async def click_profile(thread_id, proposal_id, confirm):
    from psychef.graph import resolve_profile_proposal

    if proposal_id:
        applied = await resolve_profile_proposal(thread_id, proposal_id, confirm=confirm)
        if not applied:
            gr.Info("This proposal is no longer pending.")
            return gr.skip(), gr.skip(), settings_allergies()
    return gr.update(visible=False), None, settings_allergies()


async def confirm_change(thread_id, proposal_id):
    return await click_profile(thread_id, proposal_id, True)


async def cancel_change(thread_id, proposal_id):
    return await click_profile(thread_id, proposal_id, False)


def play_card(index, notes):
    if index is None or not notes:
        return None
    note = notes[index]
    audio, _ = speak(note["answer"], note["agent"], CONFIG)
    return audio


async def new_case(thread_id):
    if not CONFIG["ui"]["use_stub_graph"]:
        from psychef.graph import drop_profile_proposal

        await drop_profile_proposal(thread_id)
        profile.end_session(profile.proposal_owner("local", thread_id, {"scope": "this_session"}))
    return [], uuid.uuid4().hex, {}, None, gr.update(visible=False), [], gr.update(choices=[], value=None), None, None, None, None, None


def build_app():
    with gr.Blocks(title="Psy-Chef") as app:
        thread_id = gr.State(lambda: uuid.uuid4().hex)
        pending = gr.State(None)
        notes = gr.State([])

        with gr.Sidebar():
            gr.Markdown("## Psy-Chef")
            lead = gr.Radio(["shawn", "gus"], value=CONFIG["leads"]["default"], label="Lead")
            voice_reply = gr.Checkbox(value=CONFIG["ui"]["voice_reply"], label="Voice reply")
            with gr.Accordion("Your profile", open=False):
                allergies = gr.CheckboxGroup(
                    list(EU14),
                    label="Allergies (EU 14)",
                    interactive=True,
                    info="Changes here update your saved allergies.",
                )
            status = gr.Markdown(status_markdown())
            refresh = gr.Button("Refresh status", size="sm")
            new_case_button = gr.Button("New case")

        with gr.Row():
            with gr.Column(scale=3):
                chatbot = gr.Chatbot(label="Case", height=560)
                with gr.Row(visible=False) as confirm_row:
                    confirm_md = gr.Markdown()
                    confirm = gr.Button("Confirm", variant="primary", scale=0)
                    cancel = gr.Button("Cancel", scale=0)
                with gr.Row():
                    textbox = gr.Textbox(placeholder="Ask Shawn anything about cooking...", show_label=False, scale=4)
                    send = gr.Button("Send", variant="primary", scale=1)
                audio_in = gr.Audio(sources=["microphone", "upload"], type="filepath", label="Voice note")
                reply_audio = gr.Audio(label="Lead's reply", autoplay=True, interactive=False)
                with gr.Row():
                    card_pick = gr.Dropdown(choices=[], label="Read a specialist card aloud", type="value", scale=3)
                    card_audio = gr.Audio(label="Card", interactive=False, scale=2)
            with gr.Column(scale=2):
                with gr.Tab("Case file"):
                    case_json = gr.JSON()
                with gr.Tab("Evidence"):
                    evidence = gr.Dataframe(wrap=True)
                with gr.Tab("Tool calls"):
                    tools = gr.Dataframe(wrap=True)
                with gr.Tab("Telemetry"):
                    session_md = gr.Markdown()
                    llm_calls = gr.Dataframe(label="Model calls this turn")
                    voice_calls = gr.Dataframe(label="Speech-to-text and TTS this turn")
                with gr.Tab("Pantry"):
                    gr.Markdown("Live from `pantry://items` once the pantry MCP server is running.")
                with gr.Tab("Guards"):
                    guards = gr.Dataframe()

        outputs = [
            chatbot,
            textbox,
            audio_in,
            lead,
            reply_audio,
            case_json,
            evidence,
            tools,
            guards,
            llm_calls,
            voice_calls,
            session_md,
            confirm_row,
            confirm_md,
            pending,
            card_pick,
            notes,
        ]
        inputs = [textbox, audio_in, chatbot, lead, voice_reply, thread_id]
        send.click(respond, inputs, outputs)
        textbox.submit(respond, inputs, outputs)
        audio_in.stop_recording(respond, inputs, outputs)
        audio_in.upload(respond, inputs, outputs)
        app.load(settings_allergies, None, allergies)
        allergies.select(edit_allergy, None, allergies)
        confirm.click(confirm_change, [thread_id, pending], [confirm_row, pending, allergies])
        cancel.click(cancel_change, [thread_id, pending], [confirm_row, pending, allergies])
        card_pick.change(play_card, [card_pick, notes], [card_audio])
        refresh.click(status_markdown, None, status)
        new_case_button.click(new_case, thread_id, [chatbot, thread_id, case_json, pending, confirm_row, notes,
                                                   card_pick, card_audio, reply_audio, evidence, tools, guards])
    return app


if __name__ == "__main__":
    build_app().launch(server_name=CONFIG["ui"]["host"], server_port=CONFIG["ui"]["port"])
