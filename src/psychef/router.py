# Embedding router for E3: k nearest train utterances vote for their routes; zero model tokens.
import numpy as np

from psychef.retrieve import embedder


def embed(texts, settings):
    vectors = np.array(embedder(settings).get_text_embedding_batch(list(texts)))
    return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


def votes(query_vector, train_vectors, train_routes, k):
    similarity = train_vectors @ query_vector
    nearest = np.argsort(-similarity, kind="stable")[:k]
    shares = {}
    for index in nearest:
        for route in train_routes[index]:
            shares[route] = shares.get(route, 0.0) + 1 / k
    # rounded so that 0.2 + 0.2 and 0.4 count as the same vote
    return dict(sorted(((route, round(share, 6)) for route, share in shares.items()), key=lambda item: -item[1]))


def pick(shares, min_share, limit):
    top = max(shares.values())
    # small talk wins when it has the top vote (a tie included), and then alone
    if shares.get("none") == top:
        return ["none"], round(top, 3)
    chosen = [route for route, share in shares.items() if share >= min_share and route != "none"][:limit]
    return chosen or [next(iter(shares))], round(top, 3)
