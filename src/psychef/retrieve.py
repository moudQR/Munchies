import chromadb
from llama_index.core import StorageContext
from llama_index.core.retrievers import AutoMergingRetriever
from llama_index.core.storage.docstore import SimpleDocumentStore
from llama_index.core.vector_stores import FilterCondition, FilterOperator, MetadataFilter, MetadataFilters
from sentence_transformers import CrossEncoder

from psychef.config import ROOT, load_config
from psychef.ingest import docstore_path, load_embedder, open_index, profile_filters

_embedders, _indexes, _docstores, _rerankers = {}, {}, {}, {}


class CollectionMissing(LookupError):
    pass


def embedder(settings=None):
    retrieval = (settings or load_config())["retrieval"]
    if retrieval["embedder"] not in _embedders:
        _embedders[retrieval["embedder"]] = load_embedder(retrieval)
    return _embedders[retrieval["embedder"]]


def reranker(settings):
    retrieval = settings["retrieval"]
    if retrieval["reranker_model"] not in _rerankers:
        _rerankers[retrieval["reranker_model"]] = CrossEncoder(
            retrieval["reranker_model"], device=retrieval["embed_device"]
        )
    return _rerankers[retrieval["reranker_model"]]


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
    rerank = settings["retrieval"]["reranker"]
    fetch = max(k, settings["retrieval"]["rerank_candidates"]) if rerank else k
    # every profile allergen is an exclusion filter applied inside Chroma, before ranking (SAFETY_SPEC §3.4 #2)
    retriever = index_for(collection, settings).as_retriever(
        similarity_top_k=fetch,
        filters=build_filters(collection, diet, allergens, area, settings["retrieval"]["collection_prefix"]),
    )
    storage = merging_storage(collection, settings)
    if storage is not None:
        retriever = AutoMergingRetriever(retriever, storage)
    # an empty list means nothing fits the profile: the caller says so and never retries without the filters
    rows = [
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
    if not rerank or not rows:
        return rows[:k]
    mode = settings["retrieval"]["reranker_mode"]
    # gated: first two vector scores far apart means the vector search is sure, so the slow cross-encoder is skipped
    gap = rows[0]["score"] - rows[1]["score"] if len(rows) > 1 else 1.0
    if mode == "gated" and gap >= settings["retrieval"]["rerank_gate_gap"]:
        return rows[:k]
    # the cross-encoder only reorders hits that already passed the filters, so it cannot bring an allergen back
    scores = [float(score) for score in reranker(settings).predict([(query, row["text"]) for row in rows])]
    # sort on the raw scores: most fall below 0.001, so rounding first would turn them into ties
    order = sorted(range(len(rows)), key=lambda i: scores[i], reverse=True)
    if mode in ("rrf", "gated"):
        # reciprocal rank fusion: a chunk both the vector search and the cross-encoder rank high wins
        rrf_k, rerank_rank = settings["retrieval"]["rrf_k"], {i: rank for rank, i in enumerate(order, start=1)}
        order = sorted(range(len(rows)), key=lambda i: 1 / (rrf_k + i + 1) + 1 / (rrf_k + rerank_rank[i]), reverse=True)
    order = order[:k]
    for i in order:
        rows[i]["rerank_score"] = float(f"{scores[i]:.4g}")
    return [rows[i] for i in order]
