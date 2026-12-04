import httpx
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from ollama import ResponseError
from pydantic import Field


class ScriptedModel(BaseChatModel):
    responses: list
    calls: int = 0
    prompts: list = Field(default_factory=list)

    @property
    def _llm_type(self):
        return "scripted"

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        reply = self.responses[self.calls]
        self.calls += 1
        self.prompts.append(messages)
        message = reply if isinstance(reply, AIMessage) else AIMessage(reply)
        return ChatResult(generations=[ChatGeneration(message=message)])

    def bind_tools(self, tools, **kwargs):
        return self


class DownModel(ScriptedModel):
    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        raise httpx.ConnectError("connection refused")


class OutOfMemoryModel(ScriptedModel):
    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        raise ResponseError("cudaMalloc failed: out of memory", 500)


class CrashedRunnerModel(ScriptedModel):
    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        raise ValueError("No data received from Ollama stream.")


class BuggyModel(ScriptedModel):
    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        raise ValueError("a real bug, not the runtime")
