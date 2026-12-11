import operator
from typing import Annotated, Literal, NotRequired, TypedDict

from langgraph.graph.message import add_messages

LEADS = ("shawn", "gus")
SPECIALISTS = ("jules", "despereaux", "henry", "woody", "buzz", "madeleine", "lassiter")

Lead = Literal["shawn", "gus"]
Specialist = Literal["jules", "despereaux", "henry", "woody", "buzz", "madeleine", "lassiter"]


class Evidence(TypedDict):
    id: str
    collection: str
    recipe_id: str | None
    section: str | None
    score: float
    rerank_score: float | None
    text: str


class ToolEvent(TypedDict):
    server: str
    kind: Literal["tool", "resource", "proposal"]
    name: str
    args: dict
    result: str
    ms: float
    ok: bool


class Note(TypedDict):
    agent: str
    flair: str
    answer: str
    sources: list[str]
    handoff: list[str]


class GuardEvent(TypedDict):
    layer: str
    check: str
    verdict: str
    score: float | None
    ms: NotRequired[float]


class Gate(TypedDict):
    blocked: bool
    by: str | None
    line: str | None


class Profile(TypedDict):
    allergies: list[str]
    intolerances: list[str]
    diets: list[str]
    dislikes: list[str]
    guests: list[str]


class Case(TypedDict):
    specialists: list[str]
    args: dict
    reply: str | None
    profile_change: dict | None
    attempts: int


class LeadAnswer(TypedDict):
    lead: str
    flair: str
    answer: str
    credits: list[str]
    warnings: NotRequired[list[str]]  # Lassiter's fixed lines, written by the final gate's code


class State(TypedDict, total=False):
    messages: Annotated[list, add_messages]
    turn_id: str
    input_mode: Literal["text", "voice"]
    question: str
    lead: Lead
    profile: Profile
    case: Case | None
    queue: list[list[str]] | None
    stage: list[str]
    done: list[str]
    active_recipe_id: str | None
    active_recipe_hint: str | None
    current_step: int | None
    evidence: Annotated[list[Evidence], operator.add]
    tool_events: Annotated[list[ToolEvent], operator.add]
    notes: Annotated[list[Note], operator.add]
    guard_events: Annotated[list[GuardEvent], operator.add]
    gate: Gate | None
    answer: LeadAnswer | None
    profile_proposal_id: str | None
    pending_profile_change: dict | None
    pending_pantry_change: dict | None
    counters: dict


def blocked_allergens(profile):
    return sorted(set(profile["allergies"]) | set(profile["intolerances"]) | set(profile["guests"]))
