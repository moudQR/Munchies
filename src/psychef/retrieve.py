import chromadb
from llama_index.core import StorageContext
from llama_index.core.retrievers import AutoMergingRetriever
from llama_index.core.storage.docstore import SimpleDocumentStore
from llama_index.core.vector_stores import FilterCondition, FilterOperator, MetadataFilter, MetadataFilters

from psychef.config import ROOT, load_config
from psychef.ingest import docstore_path, load_embedder, open_index, profile_filters

_embedders, _indexes, _docstores = {}, {}, {}


class CollectionMissing(LookupError):
    pass


def embedder(settings=None):
    retrieval = (settings or load_config())["retrieval"]
    if retrieval["embedder"] not in _embedders:
        _embedders[retrieval["embedder"]] = load_embedder(retrieval)
    return _embedders[retrieval["embedder"]]


def index_for(collection, settings):
    chroma = ROOT / settings["paths"]["chroma"]
    key = (str(chroma), collection, settings["retrieval"]["embedder"])
    if key not in _indexes:
        names = [c.name for c in chromadb.PersistentClient(path=str(chroma)).list_collections()]
        if collection not in names:
            raise CollectionMissing(collection)
        _indexes[key] = open_index(collection, chroma, embedder(settings))
    return _indexes[key]


def merging_storage(collection, settings):
    # C4 keeps its parent nodes in a docstore file; without it there is nothing to merge into
    path = docstore_path(settings, collection)
    if not path.exists():
        return None
    if str(path) not in _docstores:
        docstore = SimpleDocumentStore.from_persist_path(str(path))
        _docstores[str(path)] = StorageContext.from_defaults(docstore=docstore)
    return _docstores[str(path)]


def build_filters(collection, diet, allergens, area, recipe_prefix=None):
    filters = []
    recipe_prefix = recipe_prefix or load_config()["retrieval"]["collection_prefix"]
    # only recipes carry allergen_* and diet_* flags (KNOWLEDGE_SPEC §2); a filter on a missing key matches nothing
    if collection.startswith(recipe_prefix):
        profile = profile_filters(allergens, diet)
        filters += profile.filters if profile else []
    if area and collection == "kb_henry":
        filters.append(MetadataFilter(key="area", value=area, operator=FilterOperator.EQ))
    return MetadataFilters(filters=filters, condition=FilterCondition.AND) if filters else None


def retrieve(collection, query, k, diet=(), allergens=(), area=None, settings=None):
    settings = settings or load_config()
    # every profile allergen is an exclusion filter applied inside Chroma, before ranking (SAFETY_SPEC §3.4 #2)
    retriever = index_for(collection, settings).as_retriever(
        similarity_top_k=k,
        filters=build_filters(collection, diet, allergens, area, settings["retrieval"]["collection_prefix"]),
    )
    storage = merging_storage(collection, settings)
    if storage is not None:
        retriever = AutoMergingRetriever(retriever, storage)
    # an empty list means nothing fits the profile: the caller says so and never retries without the filters
    return [
        {
            "id": hit.node.node_id,
            "collection": collection,
            "recipe_id": hit.node.metadata.get("recipe_id"),
            "title": hit.node.metadata.get("title"),
            "section": hit.node.metadata.get("section"),
            "score": round(hit.score, 4) if hit.score is not None else None,
            "rerank_score": None,
            "text": hit.node.get_content(),
        }
        for hit in retriever.retrieve(query)
    ]
