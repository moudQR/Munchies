import argparse
import csv
import json
import time
from pathlib import Path

import chromadb
from llama_index.core import StorageContext, VectorStoreIndex
from llama_index.core.node_parser import (
    HierarchicalNodeParser,
    SemanticSplitterNodeParser,
    SentenceSplitter,
    get_leaf_nodes,
)
from llama_index.core.schema import Document, TextNode
from llama_index.core.storage.docstore import SimpleDocumentStore
from llama_index.core.vector_stores import FilterCondition, FilterOperator, MetadataFilter, MetadataFilters
from llama_index.vector_stores.chroma import ChromaVectorStore

from psychef.config import ROOT, load_config
from psychef.recipe import EU14
from psychef.validate import check_recipe, load_allergen_terms, load_recipes, recipe_allergens

DIET_KEYS = ("vegetarian", "vegan", "gluten_free", "dairy_free", "nut_free")
SAFETY_COLLECTION = "kb_safety"


def recipe_metadata(recipe, terms=None):
    # union of the curator's tag and the recomputed list: a missed allergen is worse than an extra one
    allergens = set(recipe.allergens) | set(recipe_allergens(recipe, terms) if terms else {})
    metadata = {
        "recipe_id": recipe.id,
        "title": recipe.title,
        "cuisine": recipe.cuisine,
        "course": recipe.course,
        "total_min": recipe.time.total_min,
    }
    # 0/1 ints, not bools: LlamaIndex filters refuse bool values, and both sides must use the same type
    metadata.update({f"diet_{key}": int(getattr(recipe.diet, key)) for key in DIET_KEYS})
    metadata.update({f"allergen_{key}": int(key in allergens) for key in EU14})
    return metadata


def format_qty(qty):
    return str(int(qty)) if qty == int(qty) else str(qty)


def ingredient_line(ingredient):
    prep = f", {ingredient.prep}" if ingredient.prep else ""
    if ingredient.unit == "to_taste":
        return f"- {ingredient.item}{prep}, to taste"
    unit = "" if ingredient.unit == "piece" else f" {ingredient.unit.replace('_', ' ')}"
    return f"- {format_qty(ingredient.qty)}{unit} {ingredient.item}{prep}"


def recipe_sections(recipe, steps_per_node):
    t, diet = recipe.time, [key.replace("_", "-") for key in DIET_KEYS if getattr(recipe.diet, key)]
    overview = [
        f"Cuisine: {recipe.cuisine}. Course: {recipe.course}. Serves {recipe.servings}.",
        f"Time: prep {t.prep_min} min, cook {t.cook_min} min, total {t.total_min} min.",
        f"Diet: {', '.join(diet) or 'none of the tags'}. Allergens: {', '.join(recipe.allergens) or 'none listed'}.",
    ]
    if recipe.equipment:
        overview.append(f"Equipment: {', '.join(recipe.equipment)}.")
    sections = [
        ("overview", "overview", overview),
        ("ingredients", "ingredients", [ingredient_line(i) for i in recipe.ingredients]),
    ]
    for start in range(0, len(recipe.steps), steps_per_node):
        chunk = recipe.steps[start : start + steps_per_node]
        first, last = start + 1, start + len(chunk)
        lines = [f"{n}. {step}" for n, step in enumerate(chunk, start=first)]
        sections.append((f"steps_{first}", f"steps {first}-{last}", lines))
    extras = [f"Tip: {tip}" for tip in recipe.tips]
    extras += [f"Instead of {s.for_}: {s.use} ({s.why})" for s in recipe.substitutions]
    if extras:
        sections.append(("tips", "tips and substitutions", extras))
    return sections


def c2_nodes(recipe, metadata, steps_per_node):
    nodes = []
    for key, label, lines in recipe_sections(recipe, steps_per_node):
        # the header line keeps every chunk tied to its recipe when it is retrieved on its own
        text = f"{recipe.title}: {label}\n" + "\n".join(lines)
        section = "steps" if key.startswith("steps") else key
        node = TextNode(id_=f"{recipe.id}:{key}", text=text, metadata={**metadata, "section": section})
        node.excluded_embed_metadata_keys = list(node.metadata)
        node.excluded_llm_metadata_keys = list(node.metadata)
        nodes.append(node)
    return nodes


def recipe_text(recipe, steps_per_node):
    parts = [f"{recipe.title}"]
    for _, label, lines in recipe_sections(recipe, steps_per_node):
        parts.append(f"{label.capitalize()}:\n" + "\n".join(lines))
    return "\n\n".join(parts)


def recipe_document(recipe, metadata, steps_per_node):
    document = Document(
        id_=recipe.id, text=recipe_text(recipe, steps_per_node), metadata={**metadata, "section": "mixed"}
    )
    document.excluded_embed_metadata_keys = list(document.metadata)
    document.excluded_llm_metadata_keys = list(document.metadata)
    return document


def c1_nodes(recipe, metadata, chunk_size, overlap, steps_per_node):
    document = recipe_document(recipe, metadata, steps_per_node)
    nodes = SentenceSplitter(chunk_size=chunk_size, chunk_overlap=overlap).get_nodes_from_documents([document])
    for n, node in enumerate(nodes):
        node.id_ = f"{recipe.id}:c1_{chunk_size}_{n}"
    return nodes


def c3_nodes(documents, embed_model, buffer_size, percentile):
    parser = SemanticSplitterNodeParser(
        buffer_size=buffer_size, breakpoint_percentile_threshold=percentile, embed_model=embed_model
    )
    nodes, count = parser.get_nodes_from_documents(documents), {}
    for node in nodes:
        recipe_id = node.metadata["recipe_id"]
        node.id_ = f"{recipe_id}:c3_{count.get(recipe_id, 0)}"
        count[recipe_id] = count.get(recipe_id, 0) + 1
    return nodes


def c4_nodes(documents, chunk_sizes, overlap):
    # ids stay as LlamaIndex made them: the parent/child links point at them
    all_nodes = HierarchicalNodeParser.from_defaults(
        chunk_sizes=chunk_sizes, chunk_overlap=overlap
    ).get_nodes_from_documents(documents)
    return get_leaf_nodes(all_nodes), all_nodes


def strategy_names(retrieval):
    return [f"c1_{size}" for size in retrieval["c1_sizes"]] + ["c2", "c3", "c4"]


def strategy_nodes(strategy, recipes, terms, retrieval, embed_model):
    steps = retrieval["c2_steps_per_node"]
    metadata = {recipe.id: recipe_metadata(recipe, terms) for recipe in recipes}
    if strategy.startswith("c1_"):
        size = int(strategy.split("_")[1])
        return [n for r in recipes for n in c1_nodes(r, metadata[r.id], size, retrieval["c1_overlap"], steps)], None
    if strategy == "c2":
        return [n for r in recipes for n in c2_nodes(r, metadata[r.id], steps)], None
    documents = [recipe_document(r, metadata[r.id], steps) for r in recipes]
    if strategy == "c3":
        return c3_nodes(
            documents, embed_model, retrieval["c3_buffer_size"], retrieval["c3_breakpoint_percentile"]
        ), None
    if strategy == "c4":
        return c4_nodes(documents, retrieval["c4_chunk_sizes"], retrieval["c1_overlap"])
    raise ValueError(f"unknown chunking strategy '{strategy}'")


def load_embedder(retrieval):
    from llama_index.embeddings.huggingface import HuggingFaceEmbedding

    return HuggingFaceEmbedding(model_name=retrieval["embedder"], device=retrieval["embed_device"])


def build_index(nodes, collection_name, chroma_path, embed_model, docstore=None):
    client = chromadb.PersistentClient(path=str(chroma_path))
    # the index is rebuilt from scratch every time, never edited by hand (DATA_SPEC §6)
    if collection_name in [c.name for c in client.list_collections()]:
        client.delete_collection(collection_name)
    collection = client.create_collection(collection_name, metadata={"hnsw:space": "cosine"})
    vector_store = ChromaVectorStore(chroma_collection=collection)
    storage = StorageContext.from_defaults(vector_store=vector_store, docstore=docstore)
    return VectorStoreIndex(nodes, storage_context=storage, embed_model=embed_model)


def open_index(collection_name, chroma_path, embed_model):
    collection = chromadb.PersistentClient(path=str(chroma_path)).get_collection(collection_name)
    return VectorStoreIndex.from_vector_store(ChromaVectorStore(chroma_collection=collection), embed_model=embed_model)


def profile_filters(allergens=(), diet=()):
    # a key no chunk has ("nuts" instead of "tree_nuts") would filter on nothing: refuse it
    unknown = [a for a in allergens if a not in EU14] + [d for d in diet if d not in DIET_KEYS]
    if unknown:
        raise ValueError(f"unknown allergen or diet key(s) {unknown}; use the EU 14 keys from recipe.py")
    filters = [MetadataFilter(key=f"allergen_{a}", value=0, operator=FilterOperator.EQ) for a in allergens]
    filters += [MetadataFilter(key=f"diet_{d}", value=1, operator=FilterOperator.EQ) for d in diet]
    return MetadataFilters(filters=filters, condition=FilterCondition.AND) if filters else None


def docstore_path(config, collection_name):
    return ROOT / config["paths"]["docstores"] / f"{collection_name}.json"


def collection_for(config, strategy):
    return config["retrieval"]["collection_prefix"] + strategy


def load_checked_recipes(config, recipes_folder=None, allergens_path=None):
    folder = Path(recipes_folder or ROOT / config["paths"]["recipes"])
    # a typo in --recipes would otherwise load nothing and wipe the working collection
    if not folder.is_dir() or not any(folder.glob("*.json")):
        raise SystemExit(f"ingest refused: no recipe files in {folder}")
    recipes, errors = load_recipes(folder)
    terms = load_allergen_terms(allergens_path or ROOT / config["paths"]["allergens"])
    # never index a recipe the validator rejects: a wrong allergen tag would become a wrong filter
    for recipe in recipes:
        problems, _ = check_recipe(recipe, terms)
        if problems:
            errors[f"{recipe.id}.json"] = problems
    if terms is None:
        errors["allergens.csv"] = ["missing: allergens cannot be recomputed"]
    if errors:
        lines = [f"{name}: {problem}" for name, problems in errors.items() for problem in problems]
        raise SystemExit("ingest refused, fix these first (python -m psychef.validate):\n" + "\n".join(lines))
    return recipes, terms


def ingest(strategies, config, recipes_folder=None, allergens_path=None):
    retrieval, chroma = config["retrieval"], ROOT / config["paths"]["chroma"]
    recipes, terms = load_checked_recipes(config, recipes_folder, allergens_path)
    embed_model, report = load_embedder(retrieval), []
    for strategy in strategies:
        start = time.perf_counter()
        nodes, all_nodes = strategy_nodes(strategy, recipes, terms, retrieval, embed_model)
        name, docstore = collection_for(config, strategy), None
        if all_nodes is not None:
            docstore = SimpleDocumentStore()
            docstore.add_documents(all_nodes)
        build_index(nodes, name, chroma, embed_model, docstore)
        if docstore is not None:
            docstore_path(config, name).parent.mkdir(parents=True, exist_ok=True)
            docstore.persist(str(docstore_path(config, name)))
        report.append(
            {
                "strategy": strategy,
                "collection": name,
                "recipes": len(recipes),
                "nodes": len(nodes),
                "seconds": round(time.perf_counter() - start, 1),
            }
        )
    return report


def knowledge_collections(config):
    return {
        name: spec["collection"]
        for name, spec in config["specialists"].items()
        if spec["collection"] and spec["collection"].startswith("kb_")
    }


def load_knowledge(folder, config):
    collections, (low, high) = knowledge_collections(config), config["knowledge"]["body_words"]
    verified, refused, errors, seen = {}, [], [], set()
    for path in sorted(Path(folder).glob("*.jsonl")):
        for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if not line.strip():
                continue
            where = f"{path.name} line {line_no}"
            try:
                entry = json.loads(line)
            except json.JSONDecodeError as e:
                errors.append(f"{where}: not JSON ({e.msg})")
                continue
            missing = [key for key in ("id", "specialist", "subtopic", "title", "body", "source") if not entry.get(key)]
            if missing:
                errors.append(f"{where}: missing {missing}")
                continue
            if entry["id"] in seen:
                errors.append(f"{where}: duplicate id {entry['id']}")
            seen.add(entry["id"])
            if entry["specialist"] not in collections:
                errors.append(f"{where}: unknown specialist '{entry['specialist']}'")
                continue
            words = len(entry["body"].split())
            if not low <= words <= high:
                errors.append(f"{where}: body has {words} words, the spec allows {low}-{high}")
            # AI may draft, but only a teammate's check lets an entry into the index (KNOWLEDGE_SPEC rule 3)
            if not (entry.get("verified_by") or "").strip():
                refused.append(entry["id"])
                continue
            verified.setdefault(collections[entry["specialist"]], []).append(entry)
    return verified, refused, errors


def knowledge_node(entry):
    metadata = {
        "specialist": entry["specialist"],
        "subtopic": entry["subtopic"],
        "section": entry["subtopic"],
        "title": entry["title"],
        "source": entry["source"].get("name") or "",
        "verified_by": entry["verified_by"],
    }
    if entry.get("area"):
        metadata["area"] = entry["area"]
    # one entry is one node: entries are already one idea each, so they are never split (KNOWLEDGE_SPEC rule 5)
    node = TextNode(id_=entry["id"], text=f"{entry['title']}\n{entry['body']}", metadata=metadata)
    node.excluded_embed_metadata_keys = list(metadata)
    node.excluded_llm_metadata_keys = list(metadata)
    return node


def safety_node(row):
    # Lassiter reads the fact back from the CSV by the id in "section" (facts.answer_safety_question), never this text
    metadata = {"specialist": "lassiter", "section": row["id"], "title": row["topic"], "source": row["source"]}
    metadata["verified_by"] = row["verified_by"]
    node = TextNode(id_=row["id"], text=f"{row['topic']}\n{row['fact_text']}", metadata=metadata)
    node.excluded_embed_metadata_keys = list(metadata)
    node.excluded_llm_metadata_keys = list(metadata)
    return node


def load_safety_facts(config):
    with open(ROOT / config["paths"]["safety_facts"], encoding="utf-8") as f:
        rows = [{key: (value or "").strip() for key, value in row.items()} for row in csv.DictReader(f)]
    # a safety fact goes in only once a teammate has checked it against its source (KNOWLEDGE_SPEC rule 3)
    return [row for row in rows if row["verified_by"]], [row["id"] for row in rows if not row["verified_by"]]


def ingest_knowledge(config, folder=None):
    verified, refused, errors = load_knowledge(folder or ROOT / config["paths"]["knowledge"], config)
    if errors:
        raise SystemExit("knowledge ingest refused, fix these first:\n" + "\n".join(errors))
    facts, unverified = load_safety_facts(config)
    verified[SAFETY_COLLECTION] = [{"safety_row": row} for row in facts]
    refused += unverified
    chroma, report = ROOT / config["paths"]["chroma"], []
    client, embed_model = chromadb.PersistentClient(path=str(chroma)), None
    for collection in sorted(set(knowledge_collections(config).values()) | {SAFETY_COLLECTION}):
        entries = verified.get(collection, [])
        if not entries:
            # an old collection would keep serving entries that are no longer verified
            if collection in [c.name for c in client.list_collections()]:
                client.delete_collection(collection)
            report.append({"collection": collection, "nodes": 0})
            continue
        embed_model = embed_model or load_embedder(config["retrieval"])
        nodes = [safety_node(e["safety_row"]) if "safety_row" in e else knowledge_node(e) for e in entries]
        build_index(nodes, collection, chroma, embed_model)
        report.append({"collection": collection, "nodes": len(entries)})
    return report, refused


def main():
    config = load_config()
    names = strategy_names(config["retrieval"])
    parser = argparse.ArgumentParser(description="Build the Chroma recipe collections from data/recipes.")
    parser.add_argument("--strategy", default=config["retrieval"]["chunking"], choices=names + ["all"])
    parser.add_argument("--recipes", help="recipe folder (default: paths.recipes)")
    parser.add_argument("--allergens", help="allergens.csv (default: paths.allergens)")
    parser.add_argument("--knowledge", action="store_true", help="build the kb_* collections instead of recipes")
    args = parser.parse_args()
    if args.knowledge:
        report, refused = ingest_knowledge(config)
        for row in report:
            print(f"{row['collection']:<18} {row['nodes']:>4} verified entries")
        print(f"refused (no verified_by): {len(refused)}" + (f": {', '.join(refused)}" if refused else ""))
        return
    strategies = names if args.strategy == "all" else [args.strategy]
    for row in ingest(strategies, config, args.recipes, args.allergens):
        print(f"{row['collection']:<18} {row['nodes']:>4} nodes from {row['recipes']} recipes in {row['seconds']} s")


if __name__ == "__main__":
    main()
