import chromadb
from llama_index.core import StorageContext, VectorStoreIndex
from llama_index.core.node_parser import SentenceSplitter
from llama_index.core.schema import Document, TextNode
from llama_index.core.vector_stores import FilterCondition, FilterOperator, MetadataFilter, MetadataFilters
from llama_index.vector_stores.chroma import ChromaVectorStore

from psychef.recipe import EU14
from psychef.validate import recipe_allergens

DIET_KEYS = ("vegetarian", "vegan", "gluten_free", "dairy_free", "nut_free")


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


def c1_nodes(recipe, metadata, chunk_size, overlap, steps_per_node):
    document = Document(
        id_=recipe.id, text=recipe_text(recipe, steps_per_node), metadata={**metadata, "section": "mixed"}
    )
    document.excluded_embed_metadata_keys = list(document.metadata)
    document.excluded_llm_metadata_keys = list(document.metadata)
    nodes = SentenceSplitter(chunk_size=chunk_size, chunk_overlap=overlap).get_nodes_from_documents([document])
    for n, node in enumerate(nodes):
        node.id_ = f"{recipe.id}:c1_{chunk_size}_{n}"
    return nodes


def build_index(nodes, collection_name, chroma_path, embed_model):
    client = chromadb.PersistentClient(path=str(chroma_path))
    # the index is rebuilt from scratch every time, never edited by hand (DATA_SPEC §6)
    if collection_name in [c.name for c in client.list_collections()]:
        client.delete_collection(collection_name)
    collection = client.create_collection(collection_name, metadata={"hnsw:space": "cosine"})
    storage = StorageContext.from_defaults(vector_store=ChromaVectorStore(chroma_collection=collection))
    return VectorStoreIndex(nodes, storage_context=storage, embed_model=embed_model)


def open_index(collection_name, chroma_path, embed_model):
    collection = chromadb.PersistentClient(path=str(chroma_path)).get_collection(collection_name)
    return VectorStoreIndex.from_vector_store(ChromaVectorStore(chroma_collection=collection), embed_model=embed_model)


def profile_filters(allergens=(), diet=()):
    filters = [MetadataFilter(key=f"allergen_{a}", value=0, operator=FilterOperator.EQ) for a in allergens]
    filters += [MetadataFilter(key=f"diet_{d}", value=1, operator=FilterOperator.EQ) for d in diet]
    return MetadataFilters(filters=filters, condition=FilterCondition.AND) if filters else None
