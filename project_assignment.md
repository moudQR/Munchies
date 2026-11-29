# NLP & LLM Challenge: Agentic Culinary Assistant / "Flavor Chef"

Transcribed from `NLP_AgenticAI_Challenge_2026_2027.pdf` (teacher: Bram Heyns). Notes added by us are in *italics* and marked **[note]**.

## Why this challenge
Enterprise LLM engineering is moving from monolithic chatbots to **agentic architectures and standard protocols**. Agents use **RAG** for domain knowledge, open standards like the **Model Context Protocol (MCP)** to use tools without vendor lock-in, and strict **evaluation** to prevent hallucinations. We build a modular culinary assistant that balances retrieval quality, token economy, deterministic tool execution via MCP, and stateful agent orchestration.

GenAI Disclosure: follow the course GenAI policy (`../assets/GenAI_Policy.pdf`, summary in `../DL_TUTOR_GUIDE.md` §2).

## MVP ("The Core")
A working culinary agent that **routes between a vector knowledge base and at least one MCP server**, is **evaluated with Ragas**, and is **deployed locally**. Suggested: LlamaIndex + LangGraph (or alternatives) to ingest recipes, answer dietary questions, monitor token use and benchmark retrieval.

1. **Corpus curation and ingestion**
   - Curate or scrape **30–50 diverse recipes** with ingredients, instructions, cooking time and dietary tags.
   - Ingest and **experiment with chunking strategies** in LlamaIndex (e.g. sentence/token-based vs semantic/hierarchical chunking that separates ingredients from instructions).
   - Store embeddings in a **local vector store** (Chroma, Qdrant or FAISS).
2. **Fast inference and token telemetry**
   - Use **Groq's free API tier** with an open-weights model (e.g. `llama-3.1-8b-instant`).
     *[note] Groq shut `llama-3.1-8b-instant` down for free and developer tiers on **16 Aug 2026** (Groq deprecations page, read 2026-11-27). The team decided not to use Groq at all: we run open-weights Qwen3.5 models locally with Ollama, which is the brief's own Zero-Cloud extension (PLAN.md, decision D2). To confirm with Bram.*
   - Instrument token tracking (**prompt_tokens, completion_tokens, latency/TTFT**) in the agent harness to monitor context-window economics.
3. **Agent orchestration (LangGraph) and MCP**
   - A **stateful agent harness in LangGraph**.
   - **At least one MCP connection** (e.g. via `langchain-mcp-adapters` or FastMCP). Examples:
     - *MCP tool*: a microservice for deterministic unit conversion (grams to cups) and recipe serving scaling.
     - *MCP resource*: a dynamic pantry/fridge inventory server that exposes available ingredients to the agent.
   - **Agent routing**: the model must decide correctly whether to retrieve recipe knowledge (LlamaIndex), call the MCP server, or answer conversationally.
4. **Quantitative evaluation (Ragas as LLM-as-a-judge)**
   - An evaluation set of **15–20 ground-truth queries** covering ingredient lookups, substitutions and conversions.
   - Benchmark with Ragas on **Context Precision, Context Recall and Faithfulness**.
5. **Local UI**
   - A local interface (Streamlit or similar) that shows the **conversation, retrieved context chunks, active MCP tool calls, and live token/latency telemetry**.
     *[note] We use Gradio (PLAN.md, decision D17).*

## Extensions ("The Extra Mile", extra credit)
Pick one or more once the MVP is solid:
- **Zero-cloud / edge (Ollama / vLLM)**: replace Groq with a local model; profile VRAM, local tokens/sec, quantization behaviour.
- **Advanced retrieval and re-ranking**: cross-encoder re-ranker (e.g. BGE-Reranker, Cohere) after vector retrieval; **measure the Ragas delta**.
- **GraphRAG**: ingredient relationships in a graph database (Neo4j) for multi-hop dietary substitutions.
- **Safety rails (NeMo Guardrails)**: enforce culinary safety rules (toxic combinations, hazardous allergy advice, jailbreaks).

## Rubric
"The final score prioritizes **engineering methodology and conceptual depth** over raw dashboard aesthetics."

| Criterion | % | Formative checkpoints (process) | Final oral defense (mastery) |
|---|---:|---|---|
| Data Curation & Chunking Strategy | 25 | Quality of curated recipes, chunking trade-offs, vector store implementation | Defend how chunk granularity affects retrieval quality; explain boundary handling and semantic fragmentation |
| Agent Orchestration & MCP Integration | 35 | Sound LangGraph state machine, reliable routing between retrieval and tools, clean integration of ≥1 MCP server | Conceptual grasp of agent state management, graph flow control, MCP protocol mechanics, tool schemas |
| Evaluation & Diagnostic Iteration | 20 | Rigorous Ragas benchmarking (context precision/recall, faithfulness), active error logging, targeted hypotheses to reduce hallucinations | Pull up concrete failure cases live; diagnose whether errors come from **under-retrieval, bad embeddings or LLM reasoning failures**, without treating the model as a black box |
| Telemetry, Local Pipeline & UI | 10 | Working local UI (Streamlit) with live token overhead, latency, MCP tool calls, retrieved source chunks | Explain the data lifecycle from prompt through agent nodes to output; analyse the cost/latency trade-offs of token use |
| Process & GenAI Transparency | 10 | Responds to checkpoint feedback; critical, transparent, documented AI use | Individual code accountability; walk through and defend choices live without AI |

**Grading cap**: a fully working MVP with clean analysis earns **up to 85%**. Going above 85% requires **one Extra Mile track, built and successfully defended**.

## Dates
From the course planning slide (`../DL_TUTOR_GUIDE.md` §1, "Week 9–12 NLP & LLM"). The slide says "Planning*", so **confirm on Canvas**.

| Date | What |
|---|---|
| Fri 27 Nov 2026 | Week 9: NLP & LLM lessons start |
| Fri 4 Dec 2026 | Week 10: lesson + likely weekly follow-up (formative checkpoint) |
| **Fri 11 Dec 2026** | **Deadline** (week 11); upload time to confirm on Canvas |
| **Fri 18 Dec 2026** | **Evaluation / oral defense** (week 12) |

Weight: 20% of the course (permanent evaluation is 60%, three team projects of 20% each). AIAS level 5 (AI use mandatory, full ownership). The written exam (40%) is closed book and also covers NLP theory.
