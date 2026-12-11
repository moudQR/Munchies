"""NeMo runs the same Python checks as the standalone graph nodes."""
import logging
from contextvars import ContextVar

from psychef.config import ROOT

_request = ContextVar("psychef_rail_request")


async def _check(role):
    expected, check, results = _request.get()
    if role != expected or results:
        raise RuntimeError("Unexpected NeMo action")
    update = await check()
    results.append(update)
    return bool((update.get("gate") or {}).get("blocked"))


async def _input():
    return await _check("user")


async def _output():
    return await _check("assistant")


class NemoChecks:
    def __init__(self):
        from nemoguardrails import Guardrails, RailsConfig

        config = RailsConfig.from_path(str(ROOT / "security/nemo_config"))
        self.rails = Guardrails(config, use_iorails=False)
        self.rails.register_action(_input, "psychef_input")
        self.rails.register_action(_output, "psychef_output")

    async def run(self, role, state, check):
        from psychef.guards import UNAVAILABLE, blocked, decision

        results = []
        token = _request.set((role, check, results))
        try:
            content = state["question"] if role == "user" else state["answer"]["answer"]
            result = await self.rails.check_async([{"role": role, "content": content}])
        except Exception as exc:
            logging.getLogger(__name__).error("NeMo check failed (%s)", type(exc).__name__)
            return blocked("vick", UNAVAILABLE, [decision("L6", "nemo_error", "block")])
        finally:
            _request.reset(token)
        expected = "blocked" if results and (results[0].get("gate") or {}).get("blocked") else "passed"
        if len(results) != 1 or result.status.value != expected:
            return blocked("vick", UNAVAILABLE, [decision("L6", "nemo_error", "block")])
        update = results[0]
        update["guard_events"].append(decision("L6", "nemo", expected))
        return update
