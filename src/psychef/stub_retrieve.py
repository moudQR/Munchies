# Stand-in for Mohammed's retrieve.py with the agreed signature (ORCHESTRATION_PLAN §3), built on his ingest.py.
import chromadb
from llama_index.core.vector_stores import FilterCondition, FilterOperator, MetadataFilter, MetadataFilters
from llama_index.embeddings.huggingface import HuggingFaceEmbedding

from psychef.config import ROOT, load_config
from psychef.ingest import open_index, profile_filters

_embedders = {}
_indexes = {}


class CollectionMissing(LookupError):
    pass


def embedder(settings):
    name = settings["retrieval"]["embedder"]
    if name not in _embedders:
        _embedders[name] = HuggingFaceEmbedding(model_name=name, device="cpu")
    return _embedders[name]


def index_for(collection, settings):
    chroma = ROOT / settings["paths"]["chroma"]
    key = (str(chroma), collection, settings["retrieval"]["embedder"])
    if key not in _indexes:
        names = [c.name for c in chromadb.PersistentClient(path=str(chroma)).list_collections()]
        if collection not in names:
            raise CollectionMissing(collection)
        _indexes[key] = open_index(collection, chroma, embedder(settings))
    return _indexes[key]


def build_filters(collection, diet, allergens, area):
    filters = []
    # only recipes carry allergen_* and diet_* flags (KNOWLEDGE_SPEC §2); a filter on a missing key matches nothing
    if collection.startswith("recipes_"):
        profile = profile_filters(allergens, diet)
        filters += profile.filters if profile else []
    if area and collection == "kb_henry":
        filters.append(MetadataFilter(key="area", value=area, operator=FilterOperator.EQ))
    return MetadataFilters(filters=filters, condition=FilterCondition.AND) if filters else None


def retrieve(collection, query, k, diet=(), allergens=(), area=None, settings=None):
    settings = settings or load_config()
    retriever = index_for(collection, settings).as_retriever(
        similarity_top_k=k, filters=build_filters(collection, diet, allergens, area)
    )
    return [
        {
            "id": hit.node.node_id,
            "collection": collection,
            "recipe_id": hit.node.metadata.get("recipe_id"),
            "section": hit.node.metadata.get("section"),
            "score": round(hit.score, 4),
            "rerank_score": None,
            "text": hit.node.get_content(),
        }
        for hit in retriever.retrieve(query)
    ]
