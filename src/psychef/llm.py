import os
import re
from urllib.parse import urlparse

import httpx
from dotenv import load_dotenv
from langchain_core.messages import HumanMessage
from langchain_ollama import ChatOllama
from ollama import ResponseError
from pydantic import ValidationError

from psychef.config import ROOT

CODE_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$")
OPENROUTER_URL = "https://openrouter.ai/api/v1"
RUNTIME_ERRORS = (httpx.ConnectError, ConnectionError, ResponseError)
EMPTY_STREAM = "No data received from Ollama stream."


class RuntimeDown(RuntimeError):
    pass


def make_model(model_name, settings):
    runtime = settings["runtime"]
    provider = runtime["provider"]
    if provider == "ollama":
        return ChatOllama(
            model=model_name,
            base_url=runtime["ollama_url"],
            temperature=runtime["temperature"],
            num_ctx=runtime["num_ctx"],
            keep_alive=runtime["keep_alive"],
            seed=runtime["seed"],
            reasoning=runtime["thinking"],
            # local means local: an HTTP_PROXY set for the rest of the laptop would otherwise see every prompt
            client_kwargs={"trust_env": False},
        )
    load_dotenv(ROOT / ".env")
    if provider == "google":
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(model=settings["fallback"]["google_model"], temperature=runtime["temperature"])
    if provider == "openrouter":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=settings["fallback"]["openrouter_model"],
            base_url=OPENROUTER_URL,
            api_key=os.environ["OPENROUTER_API_KEY"],
            temperature=runtime["temperature"],
        )
    raise ValueError(f"Unknown runtime.provider in config: {provider}")


def make_models(settings):
    names = {
        "shawn": settings["models"]["lead_shawn"],
        "gus": settings["models"]["lead_gus"],
        "specialist": settings["models"]["specialists"],
    }
    built = {}
    models = {}
    for role, name in names.items():
        if name not in built:
            built[name] = make_model(name, settings)
        models[role] = built[name]
    return models


def validation_summary(error):
    problems = [f"{'.'.join(str(part) for part in e['loc']) or 'reply'}: {e['msg']}" for e in error.errors()]
    return "; ".join(problems[:3])


async def call_model(model, messages, run_config=None, **kwargs):
    try:
        return await model.ainvoke(messages, config=run_config, **kwargs)
    except RUNTIME_ERRORS as error:
        raise RuntimeDown(str(error)) from error
    except ValueError as error:
        # langchain-ollama's only sign that the runner died mid-answer (seen on 4 Dec after a std::bad_alloc)
        if str(error) != EMPTY_STREAM:
            raise
        raise RuntimeDown(str(error)) from error


async def ask_json(model, messages, schema, run_config=None, retries=1, max_tokens=None):
    kwargs = {}
    if isinstance(model, ChatOllama):
        kwargs["format"] = schema.model_json_schema()
        if max_tokens:
            model = model.model_copy(update={"num_predict": max_tokens})
    attempt = list(messages)
    reply = None
    for number in range(1, retries + 2):
        reply = await call_model(model, attempt, run_config, **kwargs)
        text = CODE_FENCE.sub("", str(reply.content).strip())
        try:
            return schema.model_validate_json(text), reply, number
        except ValidationError as error:
            fix = (
                f"That reply did not match the JSON schema ({validation_summary(error)}). Send the corrected JSON only."
            )
            attempt = list(messages) + [reply, HumanMessage(fix)]
    return None, reply, retries + 1


def is_local(settings):
    runtime = settings["runtime"]
    loopback = urlparse(runtime["ollama_url"]).hostname in ("127.0.0.1", "localhost", "::1")
    names = [str(settings["models"][role]) for role in ("lead_shawn", "lead_gus", "specialists")]
    # "ollama" alone isn't enough: the URL could be another machine, and a "-cloud" tag runs on Ollama Cloud
    return runtime["provider"] == "ollama" and loopback and not any(re.search(r"[-:]cloud$", n) for n in names)
