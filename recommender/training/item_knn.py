"""Shared scoring for the benchmark and local research demo."""

import numpy as np


def top_items(scores, candidates, excluded, k):
    allowed = candidates.copy()
    allowed[excluded] = False
    indices = np.flatnonzero(allowed & np.isfinite(scores))
    if len(indices) > k:
        threshold = np.partition(scores[indices], -k)[-k]
        higher = indices[scores[indices] > threshold]
        tied = indices[scores[indices] == threshold][: k - len(higher)]
        indices = np.concatenate((higher, tied))
    return indices[np.lexsort((indices, -scores[indices]))][:k]


def content_scores(history, features):
    profile = np.asarray((history @ features).toarray()).ravel()
    norm = np.linalg.norm(profile)
    if not norm:
        return np.zeros(features.shape[0], dtype=np.float32)
    return np.asarray(features @ (profile / norm)).ravel()


def item_knn_scores(weighted_history, similarity):
    scores = (weighted_history @ similarity).toarray().ravel()
    return np.where(scores > 0, scores, -np.inf)


COLD_TAG_WEIGHTS = {
    "content_genre": 0.0,
    "genre75_tags25": 0.25,
    "genre50_tags50": 0.50,
    "genre25_tags75": 0.75,
    "content_tags": 1.0,
}


def cold_content_scores(genre, tags, cold_candidates):
    genre = genre / max(float(genre[cold_candidates].max(initial=0)), 1e-12)
    tags = tags / max(float(tags[cold_candidates].max(initial=0)), 1e-12)
    scores = {
        name: (1 - weight) * genre + weight * tags
        for name, weight in COLD_TAG_WEIGHTS.items()
    }
    return {name: np.where(score > 0, score, -np.inf) for name, score in scores.items()}
