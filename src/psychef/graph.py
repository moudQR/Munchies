import uuid
from contextlib import asynccontextmanager

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Overwrite, Send

from psychef import leads, specialists, stubs
from psychef.config import ROOT, config_hash, load_config
from psychef.llm import make_models
from psychef.state import SPECIALISTS, State

NEEDS_RECIPE = ("woody", "despereaux", "madeleine")


def plan_stages(chosen, args):
    chosen = list(dict.fromkeys(chosen))
    if "jules" not in chosen:
        return [chosen] if chosen else []
    shopping = args.get("pantry_action") == "shopping_list"
    after = [name for name in chosen if name in NEEDS_RECIPE or (name == "buzz" and shopping)]
    first = [name for name in chosen if name != "jules" and name not in after]
    return [stage for stage in (first, ["jules"], after) if stage]


def add_handoffs(queue, done, notes, limit):
    planned = set(done) | {name for stage in queue for name in stage}
    room = limit - len(planned)
    extra = []
    for note in notes:
        for name in note["handoff"]:
            if name in SPECIALISTS and name not in planned and name not in extra and len(extra) < room:
                extra.append(name)
    return queue + [extra] if extra else queue


def build_graph(settings=None, models=None, checkpointer=None, user_id="local"):
    settings = settings or load_config()
    models = models or make_models(settings)
    settings_hash = config_hash(settings)
    limit = settings["routing"]["max_specialists"]

    def turn_start(state):
        lead, question = leads.lead_switch(state["messages"][-1].content)
        return {
            "turn_id": uuid.uuid4().hex[:12],
            "input_mode": state.get("input_mode", "text"),
            "lead": lead or state.get("lead") or settings["leads"]["default"],
            "question": question,
            "profile": stubs.load_profile(user_id),
            "case": None,
            "queue": None,
            "stage": [],
            "done": [],
            "gate": None,
            "answer": None,
            "evidence": Overwrite([]),
            "tool_events": Overwrite([]),
            "notes": Overwrite([]),
            "guard_events": Overwrite([]),
        }

    async def lead_route(state, config):
        return await leads.route(state, models[state["lead"]], settings, config, settings_hash)

    def dispatch(state):
        queue = state.get("queue")
        if queue is None:
            queue = plan_stages(state["case"]["specialists"][:limit], state["case"]["args"])
        else:
            queue = add_handoffs(queue, state["done"], state.get("notes", []), limit)
        stage = queue[0] if queue else []
        return {"queue": queue[1:], "stage": stage, "done": state["done"] + stage}

    async def lead_answer(state, config):
        return await leads.answer(state, models[state["lead"]], settings, config, settings_hash)

    def close_turn(state):
        gate = state.get("gate") or {}
        text = gate["line"] if gate.get("blocked") else state["answer"]["answer"]
        counters = dict(state.get("counters") or {})
        if state["lead"] == "gus" and not gate.get("blocked"):
            counters["gus_answers"] = counters.get("gus_answers", 0) + 1
        return {"messages": [AIMessage(text, name=state["lead"])], "counters": counters}

    def after_vick(state):
        return "close_turn" if (state.get("gate") or {}).get("blocked") else "lead_route"

    def after_route(state):
        return "final_gate" if state.get("answer") else "dispatch"

    def send_stage(state):
        if not state["stage"]:
            return "lead_answer"
        return [Send(name, state) for name in state["stage"]]

    builder = StateGraph(State)
    builder.add_node("turn_start", turn_start)
    builder.add_node("vick_gate", stubs.vick_gate)
    builder.add_node("lead_route", lead_route)
    builder.add_node("dispatch", dispatch)
    for name in SPECIALISTS:
        builder.add_node(name, specialists.NODES[name])
        builder.add_edge(name, "dispatch")
    builder.add_node("lead_answer", lead_answer)
    builder.add_node("final_gate", stubs.final_gate)
    builder.add_node("close_turn", close_turn)

    builder.add_edge(START, "turn_start")
    builder.add_edge("turn_start", "vick_gate")
    builder.add_conditional_edges("vick_gate", after_vick, ["lead_route", "close_turn"])
    builder.add_conditional_edges("lead_route", after_route, ["dispatch", "final_gate"])
    builder.add_conditional_edges("dispatch", send_stage, [*SPECIALISTS, "lead_answer"])
    builder.add_edge("lead_answer", "final_gate")
    builder.add_edge("final_gate", "close_turn")
    builder.add_edge("close_turn", END)
    return builder.compile(checkpointer=checkpointer)


@asynccontextmanager
async def open_graph(settings=None, models=None):
    settings = settings or load_config()
    path = ROOT / settings["paths"]["checkpoints"]
    path.parent.mkdir(parents=True, exist_ok=True)
    async with AsyncSqliteSaver.from_conn_string(str(path)) as saver:
        yield build_graph(settings, models, saver)


async def run_turn(graph, text, thread_id, input_mode="text", lead=None, callbacks=None):
    payload = {"messages": [HumanMessage(text)], "input_mode": input_mode}
    if lead:
        payload["lead"] = lead
    run_config = {"configurable": {"thread_id": thread_id}, "callbacks": callbacks or []}
    return await graph.ainvoke(payload, config=run_config)
