import httpx
from langchain_core.language_models.chat_models import SimpleChatModel


class ScriptedModel(SimpleChatModel):
    responses: list[str]
    calls: int = 0

    @property
    def _llm_type(self):
        return "scripted"

    def _call(self, messages, stop=None, run_manager=None, **kwargs):
        reply = self.responses[self.calls]
        self.calls += 1
        return reply


class DownModel(ScriptedModel):
    def _call(self, messages, stop=None, run_manager=None, **kwargs):
        raise httpx.ConnectError("connection refused")
