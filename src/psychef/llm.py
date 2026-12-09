import asyncio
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
# a timeout or a dropped tunnel is a runtime that's down, not a crash
RUNTIME_ERRORS = (httpx.TransportError, ConnectionError, ResponseError)
EMPTY_STREAM = "No data received from Ollama stream."
LOOPBACK = ("127.0.0.1", "localhost", "::1")
OLLAMA_PORT = 11434  # Ollama's own default; another local port is an SSH tunnel to our server (D21)


class RuntimeDown(RuntimeError):
    pass


def drop_credentials(request):
    request.headers.pop("authorization", None)


async def drop_credentials_async(request):
    drop_credentials(request)


def endpoint(url):
    parsed = urlparse(str(url))
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return None, None
    # ollama-python reads a URL with a scheme and no port as 80 or 443, not 11434 (Codex, 9 Dec)
    return parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80)


def runtime_problem(settings):
    runtime = settings["runtime"]
    host, port = endpoint(runtime["ollama_url"])
    server = runtime["model_server"]
    if server and runtime["provider"] != "ollama":
        return "runtime.model_server is set, so runtime.provider must be ollama: typed turns would go to a hosted model"
    if runtime["provider"] != "ollama":
        return None
    if host is None:
        return "runtime.ollama_url must be an http:// URL with a host and port, like http://127.0.0.1:11434"
    # Ollama has no login, so it is only ever reached on 127.0.0.1: its own or our server's through the tunnel (D21)
    if host not in LOOPBACK:
        return "Ollama on a network address has no login: reach it through the SSH tunnel on 127.0.0.1"
    if port != OLLAMA_PORT and not server:
        return "an Ollama URL on another local port is a tunnel: name it in runtime.model_server"
    return None


def on_laptop(settings):
    runtime = settings["runtime"]
    host, port = endpoint(runtime["ollama_url"])
    local = host in LOOPBACK and port == OLLAMA_PORT
    return runtime["provider"] == "ollama" and local and not runtime["model_server"]


def ollama_client_kwargs(settings):
    # no proxy, no redirect (it would carry the prompt to another address), a time limit per call (Codex, 8-9 Dec)
    return {"trust_env": False, "follow_redirects": False, "timeout": settings["limits"]["max_turn_seconds"]}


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
            client_kwargs=ollama_client_kwargs(settings),
            # ollama-python sends OLLAMA_API_KEY as a bearer token; our Ollama needs none, the tunnel mustn't carry it
            sync_client_kwargs={"event_hooks": {"request": [drop_credentials]}},
            async_client_kwargs={"event_hooks": {"request": [drop_credentials_async]}},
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
    problem = runtime_problem(settings)
    if problem:
        raise ValueError(problem)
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
    # httpx's timeout restarts with every streamed chunk, so the whole call gets its own limit (Codex, 9 Dec)
    limit = (getattr(model, "client_kwargs", None) or {}).get("timeout")
    try:
        return await asyncio.wait_for(model.ainvoke(messages, config=run_config, **kwargs), limit)
    except TimeoutError as error:
        raise RuntimeDown(f"the model call took longer than {limit} s") from error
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
    loopback = endpoint(runtime["ollama_url"])[0] in LOOPBACK
    names = [str(settings["models"][role]) for role in ("lead_shawn", "lead_gus", "specialists")]
    # a network URL or a "-cloud" tag leaves the laptop; our GPU server counts only through an SSH tunnel (D21)
    return runtime["provider"] == "ollama" and loopback and not any(is_cloud_tag(n) for n in names)


def is_cloud_tag(name):
    return bool(re.search(r"[-:]cloud$", str(name)))
