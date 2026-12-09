import asyncio
import hashlib
import json
import os

import instructor
from dotenv import load_dotenv
from openai import AsyncOpenAI
from ragas.llms import llm_factory
from ragas.metrics.collections import ContextPrecision, ContextRecall, Faithfulness

from psychef.config import ROOT, load_config

METRICS = ["context_precision", "context_recall", "faithfulness"]


def make_judge(config=None):
    config = config or load_config()
    judge = config["judge"]
    load_dotenv(ROOT / ".env")
    timeout = judge["timeout_seconds"]
    if judge["provider"] == "google":
        client = AsyncOpenAI(
            api_key=os.environ["GOOGLE_API_KEY"], base_url=judge["base_url"], max_retries=2, timeout=timeout
        )
    elif judge["provider"] == "ollama":
        client = AsyncOpenAI(
            api_key="ollama", base_url=config["runtime"]["ollama_url"] + "/v1", max_retries=2, timeout=timeout
        )
    else:
        raise ValueError(f"Unknown judge provider: {judge['provider']}")
    # MD_JSON parses JSON out of the text, which survives Gemma's <thought> preamble.
    llm = llm_factory(
        judge["model"],
        client=client,
        mode=instructor.Mode.MD_JSON,
        temperature=judge["temperature"],
        max_tokens=judge["max_tokens"],
    )
    return {
        "context_precision": ContextPrecision(llm=llm),
        "context_recall": ContextRecall(llm=llm),
        "faithfulness": Faithfulness(llm=llm),
    }


def cache_key(metric, model, question, answer, contexts, reference):
    text = json.dumps([metric, model, question, answer, contexts, reference], ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


async def score_metric(metrics, name, question, answer, contexts, reference, config):
    metric = metrics[name]
    judge = config["judge"]
    for attempt in range(judge["retries"] + 1):
        try:
            if name == "faithfulness":
                result = await metric.ascore(user_input=question, response=answer, retrieved_contexts=contexts)
            else:
                result = await metric.ascore(user_input=question, reference=reference, retrieved_contexts=contexts)
            return result.value
        except Exception as error:
            if attempt == judge["retries"]:
                raise
            wait = judge["retry_wait_seconds"] * (attempt + 1)
            print(f"  {name}: {type(error).__name__}, retrying in {wait} s")
            await asyncio.sleep(wait)


async def score_sample(metrics, question, answer, contexts, reference, config=None, names=METRICS):
    config = config or load_config()
    cache_dir = ROOT / config["paths"]["eval_cache"] / "judge"
    cache_dir.mkdir(parents=True, exist_ok=True)
    scores = {}
    for name in names:
        path = cache_dir / f"{cache_key(name, config['judge']['model'], question, answer, contexts, reference)}.json"
        if path.exists():
            scores[name] = json.loads(path.read_text(encoding="utf-8"))["score"]
            continue
        score = await score_metric(metrics, name, question, answer, contexts, reference, config)
        path.write_text(
            json.dumps({"metric": name, "model": config["judge"]["model"], "score": score}), encoding="utf-8"
        )
        scores[name] = score
    return scores
