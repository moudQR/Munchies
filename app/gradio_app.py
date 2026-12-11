import asyncio
from base64 import b64encode
import json
import socket
import sys
import time
import urllib.request
import uuid
from pathlib import Path
from urllib.parse import urlparse

import gradio as gr
import pandas as pd

# running `python app/start_all.py` doesn't put src/ on sys.path; do it manually
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from psychef import profile, telemetry, vick
from psychef.config import config_hash, load_config
from psychef.graph import LOCAL_USER, profiles_db
from psychef.recipe import EU14
from psychef.specialists import describe
from psychef.voice import VoiceTooLong, speak, transcribe

CONFIG = load_config()
CONFIG_HASH = config_hash(CONFIG)
ASSETS = Path(__file__).resolve().with_name("assets")

if CONFIG["ui"]["use_stub_graph"]:
    from psychef import stub_graph as graph
else:
    from psychef import graph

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


def status_html():
    lights = {
        "Ollama": port_open(CONFIG["runtime"]["ollama_url"]),
        "Kitchen lab": port_open(CONFIG["mcp"]["kitchen_lab_url"]),
        "Pantry": port_open(CONFIG["mcp"]["pantry_url"]),
    }
    rows = []
    for name, up in lights.items():
        state = "Online" if up else "Offline"
        rows.append(f'<li data-state="{state.lower()}"><span>{name}</span><span>{state}</span></li>')
    if CONFIG["ui"]["use_stub_graph"]:
        rows.append('<li data-state="stub"><span>Graph</span><span>Stub mode</span></li>')
    return '<ul class="psych-status" aria-label="Service status" aria-live="polite">' + "".join(rows) + "</ul>"


def card_title(agent):
    name, domain, _ = PERSONAS.get(agent, (agent.title(), "", ""))
    return f"{name} · {domain}" if domain else name


def lead_message(result):
    gate = result.get("gate") or {}
    if gate.get("blocked"):
        return f"**{PERSONAS.get(gate.get('by'), ('Chief Vick',))[0]}:** {gate['line']}"
    answer = result["answer"]
    parts = [f"*{answer['flair']}*" if answer.get("flair") else "", answer["answer"]]
    # Lassiter's fixed lines come from code, never from the model, so they are shown apart from the answer
    parts += [f"**Lassiter:** {line}" for line in answer.get("warnings", [])]
    if answer.get("credits"):
        names = ", ".join(PERSONAS.get(name, (name.title(),))[0] for name in answer["credits"])
        parts.append(f"_Credits: {names}_")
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
    keys = ("layer", "check", "verdict", "score", "ms")
    rows = [{k: g.get(k) for k in keys} for g in result.get("guard_events", [])]
    return pd.DataFrame(rows, columns=list(keys))


def spoken_text(result):
    answer = result.get("answer") or {}
    # the warnings are said too, and a blocked turn says its fixed line, the 112 one above all (Codex, 10 Dec)
    lines = [answer.get("answer") or "", *(answer.get("warnings") or [])]
    return "\n".join(dict.fromkeys(line for line in lines if line))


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

    history.append({"role": "user", "content": f"**Voice note**\n\n{text}" if input_mode == "voice" else text})
    started = time.perf_counter()
    try:
        callbacks = [telemetry.TelemetryCallback(CONFIG)]
        result = await graph.run_turn(text, thread_id, input_mode=input_mode, lead=lead, callbacks=callbacks)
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

    case = result.get("case") or {}
    telemetry.log_turn(
        turn_id,
        thread_id,
        new_lead,
        input_mode,
        text,
        case.get("specialists") or [],
        (result.get("answer") or {}).get("answer"),
        (time.perf_counter() - started) * 1000,
        CONFIG_HASH,
        CONFIG,
    )
    for guard in result.get("guard_events", []):
        score, ms = guard.get("score"), guard.get("ms") or 0.0
        telemetry.log_guard(turn_id, guard["layer"], guard["check"], guard["verdict"], score, ms, CONFIG)

    reply_audio = None
    if voice_reply and CONFIG["voice"]["tts"]:
        try:
            reply_audio, tts_stats = speak(spoken_text(result), new_lead, CONFIG)
            telemetry.log_voice(turn_id, tts_stats, CONFIG)
        except Exception as error:
            print("TTS failed:", repr(error))

    profile_change = result.get("pending_profile_change")
    pantry_change = result.get("pending_pantry_change")
    calls, voice, session = telemetry_tables(turn_id, thread_id)
    cards = [(card_title(n["agent"]), i) for i, n in enumerate(result.get("notes", []))]
    return (
        history,
        "",
        None,
        new_lead,
        reply_audio,
        case,
        evidence_table(result),
        tool_table(result),
        guard_table(result),
        calls,
        voice,
        session,
        gr.update(visible=profile_change is not None),
        profile_text(profile_change),
        profile_change,
        gr.update(visible=pantry_change is not None),
        pantry_text(pantry_change),
        pantry_change,
        gr.update(choices=cards, value=None),
        result.get("notes", []),
    )


def skip_update(history, lead):
    return (history, gr.update(), None, lead) + (gr.update(),) * 16


def profile_text(pending):
    if not pending:
        return ""
    change = f"{pending['action']} {pending['kind']}: {pending['item']}"
    scope = pending["scope"].replace("_", " ")
    return f"Madeleine proposes: **{change}** ({scope}). Nothing changes until you click Confirm."


def pantry_text(pending):
    if not pending:
        return ""
    change = "; ".join(describe(call) for call in pending["calls"])
    return f"Buzz proposes: **{change}**. Nothing changes until you click Confirm."


async def confirm_profile(pending, thread_id):
    if not pending:
        return gr.update(visible=False), None, *profile_fields()
    stub = CONFIG["ui"]["use_stub_graph"]
    if not stub and await graph.apply_profile_change(thread_id, pending.get("id")):
        gr.Info(f"Added {pending['item']} to your profile.")
        return gr.update(visible=False), None, *profile_fields()
    # an old chip changes nothing, and a newer proposal on screen stays where it is (Codex, 10 Dec)
    gr.Warning("That proposal is no longer current. Nothing was saved.")
    return gr.update(), gr.update(), *profile_fields()


def profile_fields():
    path = profiles_db(CONFIG)
    # the panel edits saved allergies only; a guest's allergy is shown, never made permanent here (Codex, 10 Dec)
    saved = profile.load_profile(LOCAL_USER, include_session=False, path=path)
    guests = profile.load_profile(LOCAL_USER, path=path)["guests"]
    others = [item for item in saved["allergies"] if item not in EU14]
    extra = f"Intolerances: {', '.join(saved['intolerances']) or 'none'}. Guests this session: "
    extra += ", ".join(guests) or "none"
    checked = [item for item in EU14 if item in saved["allergies"]]
    return checked, ", ".join(others), extra, sorted(saved["allergies"])


def save_profile(checked, others, shown):
    path = profiles_db(CONFIG)
    wanted = set(checked) | {item.strip().lower() for item in (others or "").split(",") if item.strip()}
    # only what this panel changed since it loaded: an allergy confirmed in another tab is never removed (Codex)
    removed, added = set(shown or []) - wanted, wanted - set(shown or [])
    # the profile panel is the only place an allergy can be removed (SAFETY_SPEC §3.2)
    for item in removed:
        profile.remove_via_settings(LOCAL_USER, "allergy", item, path=path)
    for item in added:
        proposal = profile.propose(LOCAL_USER, "allergy", item, source="settings", who="settings", path=path)
        if proposal:
            profile.confirm(LOCAL_USER, proposal, path=path)
    gr.Info("Profile saved. It applies from your next message.")
    return profile_fields()


async def cancel_profile(pending, thread_id):
    if pending:
        await graph.drop_profile_proposal(thread_id, pending.get("id"))
    return gr.update(visible=False), None


async def confirm_pantry(pending, thread_id):
    if pending:
        events = await graph.apply_pantry_change(thread_id, pending["id"])
        failed = [event for event in events if not event["ok"]]
        if not events:
            gr.Warning("That proposal is no longer current. Nothing was changed.")
        elif failed:
            gr.Warning(f"{len(failed)} of {len(events)} pantry changes failed; see the Tool calls tab next turn.")
        else:
            gr.Info("Pantry updated.")
    return gr.update(visible=False), None


async def cancel_pantry(pending, thread_id):
    if pending:
        await graph.drop_pantry_change(thread_id, pending["id"])
    return gr.update(visible=False), None


def play_card(index, notes):
    if index is None or not notes:
        return None
    note = notes[index]
    audio, _ = speak(note["answer"], note["agent"], CONFIG)
    return audio


def new_thread_id():
    return uuid.uuid4().hex


def new_case():
    # a new case is a new session: a guest's allergy from the last one is dropped (SAFETY_SPEC, guests)
    profile.end_session(LOCAL_USER, path=profiles_db(CONFIG))
    empty = pd.DataFrame()
    hidden = gr.update(visible=False)
    return (
        [],
        new_thread_id(),
        {},
        empty,
        empty,
        empty,
        empty,
        empty,
        "",
        hidden,
        None,
        hidden,
        None,
        None,
        gr.update(choices=[], value=None),
        None,
        [],
    )


def warm_up():
    if CONFIG["ui"]["use_stub_graph"]:
        return
    from psychef import retrieve, specialists

    started = time.perf_counter()
    try:
        # an empty request makes Ollama load the model into the GPU; the first question timed out without it
        body = json.dumps({"model": CONFIG["models"]["lead_shawn"], "keep_alive": CONFIG["runtime"]["keep_alive"]})
        request = urllib.request.Request(CONFIG["runtime"]["ollama_url"] + "/api/generate", data=body.encode())
        urllib.request.urlopen(request, timeout=CONFIG["limits"]["max_turn_seconds"]).read()
        print(f"Model loaded in {time.perf_counter() - started:.1f} s")
    except Exception as error:
        print("Model warm-up skipped:", repr(error))
    started = time.perf_counter()
    try:
        # the first question would otherwise pay ~12 s to load the embedder and open the recipe index
        collection = specialists.collection_name(CONFIG["specialists"]["jules"], CONFIG)
        retrieve.index_for(collection, CONFIG)
        print(f"Recipe index ready in {time.perf_counter() - started:.1f} s")
    except Exception as error:
        print("Warm-up skipped:", repr(error))
    if CONFIG["guards"]["prompt_guard"]:
        started = time.perf_counter()
        try:
            # Vick's classifier runs on the CPU; loading it here keeps ~3 s off the first message
            vick.injection_score("warm up", CONFIG)
            print(f"Vick's classifier ready in {time.perf_counter() - started:.1f} s")
        except Exception as error:
            print("Vick's classifier not loaded (download it once, see README):", repr(error))


CHAT_PLACEHOLDER = """
<div class="psych-empty-case">
    <strong>What’s the case?</strong>
    <p>Ask for a recipe, a cooking technique, or ideas for what’s in your pantry.</p>
</div>
"""


def masthead_html():
    pineapple = b64encode((ASSETS / "pineapple.svg").read_bytes()).decode("ascii")
    blueberry = b64encode((ASSETS / "blueberry.svg").read_bytes()).decode("ascii")
    return f"""
    <header class="psych-masthead">
        <div class="psych-masthead__main">
            <div>
                <h1>psy-chef</h1>
                <p class="psych-masthead__subtitle">Santa Barbara cooking cases</p>
            </div>
            <div class="psych-yard">
                <figure><img src="data:image/svg+xml;base64,{pineapple}" alt="Neon pineapple sign"></figure>
                <figure class="psych-blueberry">
                    <img src="data:image/svg+xml;base64,{blueberry}" alt="The Blueberry, a blue hatchback">
                </figure>
            </div>
        </div>
        <p class="psych-board-path">local.psychef.cooking / case board</p>
    </header>
    """


def office_theme():
    colors = {
        "body_background_fill": "#566936",
        "body_text_color": "#202b15",
        "body_text_color_subdued": "#475635",
        "background_fill_primary": "#f3f5e1",
        "background_fill_secondary": "#e4ebc9",
        "block_background_fill": "*background_fill_primary",
        "code_background_fill": "*background_fill_secondary",
        "border_color_primary": "#819357",
        "border_color_accent": "#28589d",
        "color_accent_soft": "#d8e8ad",
        "link_text_color": "#1d4b8b",
        "link_text_color_hover": "#163c74",
        "link_text_color_visited": "#634270",
        "block_label_text_color": "#2e3e1a",
        "block_title_text_color": "#2e3e1a",
        "checkbox_background_color": "*input_background_fill",
        "checkbox_background_color_selected": "#426625",
        "checkbox_border_color": "*border_color_primary",
        "checkbox_label_background_fill_selected": "#d3e4a4",
        "checkbox_label_border_color_selected": "#6e8746",
        "checkbox_label_text_color_selected": "#233410",
        "input_background_fill": "#fcfdeb",
        "input_border_color_focus": "#28589d",
        "input_placeholder_color": "#586449",
        "table_even_background_fill": "#f4f6e2",
        "table_odd_background_fill": "#e6edce",
        "table_row_focus": "#d3e4a4",
        "button_primary_background_fill": "#b7d76b",
        "button_primary_background_fill_hover": "#c8e483",
        "button_primary_text_color": "#202f12",
        "button_primary_text_color_hover": "#202f12",
        "button_secondary_background_fill": "#e9eed0",
        "button_secondary_background_fill_hover": "#f6f9e3",
        "button_secondary_text_color": "#263414",
        "button_secondary_text_color_hover": "#263414",
    }
    return gr.themes.Base(
        primary_hue="lime", secondary_hue="blue", radius_size="none", font=("Verdana", "Tahoma", "sans-serif"),
    ).set(color_accent="#40651a", **colors, **{f"{name}_dark": color for name, color in colors.items()})


def office_css():
    # Embedding the bundled fallback keeps the wordmark available offline and under Gradio URL prefixes.
    font = b64encode((ASSETS / "courier-prime-bold.woff2").read_bytes()).decode("ascii")
    font_face = (
        "@font-face { font-family: 'Courier Prime'; font-weight: 700; font-display: swap; "
        f"src: url(data:font/woff2;base64,{font}) format('woff2'); }}"
    )
    return font_face + "\n" + (ASSETS / "psych.css").read_text(encoding="utf-8")


def build_app():
    # Gradio analytics compares custom font stacks with built-in fonts and can raise during launch.
    with gr.Blocks(title="Psy-Chef", analytics_enabled=False) as app:
        # a callable runs once per browser session, so every tab gets its own conversation
        thread_id = gr.State(new_thread_id)
        profile_pending = gr.State(None)
        pantry_pending = gr.State(None)
        notes = gr.State([])

        gr.HTML(masthead_html(), elem_id="psych-masthead")
        with gr.Row(elem_id="psych-workspace"):
            with gr.Column(scale=3, min_width=0, elem_id="psych-conversation"):
                gr.HTML('<div class="psych-titlebar"><h2>Case conversation</h2></div>')
                chatbot = gr.Chatbot(
                    label="Case conversation", show_label=False, height=325,
                    placeholder=CHAT_PLACEHOLDER, elem_id="psych-chat",
                )
                with gr.Row(visible=False, elem_classes=["psych-proposal"]) as profile_row:
                    profile_md = gr.Markdown()
                    profile_confirm = gr.Button("Confirm", variant="primary", scale=0)
                    profile_cancel = gr.Button("Cancel", scale=0)
                with gr.Row(visible=False, elem_classes=["psych-proposal"]) as pantry_row:
                    pantry_md = gr.Markdown()
                    pantry_confirm = gr.Button("Confirm", variant="primary", scale=0)
                    pantry_cancel = gr.Button("Cancel", scale=0)
                with gr.Row(elem_id="psych-composer"):
                    textbox = gr.Textbox(
                        label="Cooking question", placeholder="Ask a cooking question…",
                        show_label=False, scale=4, min_width=105,
                    )
                    send = gr.Button("Send", variant="primary", scale=0, min_width=74)
                    new_case_button = gr.Button("New case", scale=0, min_width=83)
                audio_in = gr.Audio(sources=["microphone", "upload"], type="filepath", label="Voice note")
                reply_audio = gr.Audio(label="Lead's reply", autoplay=True, interactive=False)
                with gr.Row():
                    card_pick = gr.Dropdown(choices=[], label="Read a specialist card aloud", type="value", scale=3)
                    card_audio = gr.Audio(label="Card", interactive=False, scale=2)
            with gr.Column(scale=1, min_width=0, elem_id="psych-controls"):
                gr.HTML('<div class="psych-titlebar"><h2>Case settings</h2></div>')
                lead = gr.Radio([("Shawn", "shawn"), ("Gus", "gus")], value=CONFIG["leads"]["default"], label="Lead")
                voice_reply = gr.Checkbox(value=CONFIG["ui"]["voice_reply"], label="Voice reply")
                with gr.Accordion("Your profile", open=False):
                    checked, others, guests, shown = profile_fields()
                    profile_shown = gr.State(shown)
                    allergies = gr.CheckboxGroup(
                        EU14, value=checked, label="Allergies (EU 14)", info="Removing an allergy is only possible here."
                    )
                    other_items = gr.Textbox(value=others, label="Other ingredients you avoid (comma-separated)")
                    guests_md = gr.Markdown(guests)
                    save = gr.Button("Save profile", size="sm")
                status = gr.HTML(status_html())
                refresh = gr.Button("Refresh status", size="sm")
            with gr.Column(scale=2, min_width=0, elem_id="psych-records"):
                gr.HTML("""
                    <div class="psych-titlebar">
                        <h2>Case records</h2><span class="psych-titlebar__file">[SBPD]</span>
                    </div>
                """)
                with gr.Tabs(overflow_behavior="wrap", elem_id="psych-tabs"):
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
            profile_row,
            profile_md,
            profile_pending,
            pantry_row,
            pantry_md,
            pantry_pending,
            card_pick,
            notes,
        ]
        inputs = [textbox, audio_in, chatbot, lead, voice_reply, thread_id]
        send.click(respond, inputs, outputs)
        textbox.submit(respond, inputs, outputs)
        audio_in.stop_recording(respond, inputs, outputs)
        audio_in.upload(respond, inputs, outputs)
        profile_fields_out = [allergies, other_items, guests_md, profile_shown]
        # each browser session loads the profile as it is now, not as it was when the server started
        app.load(profile_fields, None, profile_fields_out)
        profile_confirm.click(
            confirm_profile, [profile_pending, thread_id], [profile_row, profile_pending, *profile_fields_out]
        )
        save.click(save_profile, [allergies, other_items, profile_shown], profile_fields_out)
        profile_cancel.click(cancel_profile, [profile_pending, thread_id], [profile_row, profile_pending])
        pantry_confirm.click(confirm_pantry, [pantry_pending, thread_id], [pantry_row, pantry_pending])
        pantry_cancel.click(cancel_pantry, [pantry_pending, thread_id], [pantry_row, pantry_pending])
        card_pick.change(play_card, [card_pick, notes], [card_audio])
        refresh.click(status_html, None, status, api_name="status_markdown")
        new_case_outputs = [
            chatbot,
            thread_id,
            case_json,
            evidence,
            tools,
            guards,
            llm_calls,
            voice_calls,
            session_md,
            profile_row,
            profile_pending,
            pantry_row,
            pantry_pending,
            reply_audio,
            card_pick,
            card_audio,
            notes,
        ]
        new_case_button.click(new_case, None, new_case_outputs)
    return app


async def close_graph():
    await asyncio.wait_for(graph.close_shared_graph(), timeout=5)


if __name__ == "__main__":
    warm_up()
    # a server start is a new session, so no guest's allergy carries over from the last run
    profile.end_session(LOCAL_USER, path=profiles_db(CONFIG))
    try:
        build_app().launch(
            server_name=CONFIG["ui"]["host"],
            server_port=CONFIG["ui"]["port"],
            theme=office_theme(),
            css=office_css(),
        )
    finally:
        try:
            asyncio.run(close_graph())
        except Exception as error:
            print("Closing the graph failed:", repr(error))
