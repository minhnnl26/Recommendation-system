"""End-to-end metrics with all relevant unseen tracks in the denominator."""

import numpy as np

from hybrid_candidates import CHANNELS
from temporal_ranking import FEATURES, TreeScores


def control_scores(batch, path):
    old = TreeScores.load(path)
    scores = np.full(len(batch.items), -np.inf)
    pos = np.flatnonzero(batch.flags & CHANNELS["knn"])
    for start in range(0, len(pos), 4096):
        idx = pos[start : start + 4096]
        scores[idx] = old.predict(batch.features[idx, : len(FEATURES)])
    return scores


def measure(batch, scores, n, k, mask=15):
    if (
        len(scores) != len(batch.items)
        or (batch.truth <= 0).any()
        or sum(batch.groups) != len(scores)
    ):
        raise ValueError("Invalid scores or groups")
    discount = 1 / np.log2(np.arange(2, k + 2))
    available = ((batch.flags & mask) != 0) & np.isfinite(scores)
    cold = batch.features[:, 6] == 0
    i = 0
    rows = []
    recommended = set()
    for size, total in zip(batch.groups, batch.truth, strict=True):
        idx = i + np.flatnonzero(available[i : i + size])
        best = idx[np.lexsort((batch.items[idx], -scores[idx]))[:k]]
        recommended.update(batch.items[best].tolist())
        pos = np.flatnonzero(batch.labels[best])
        rows.append(
            (
                discount[pos].sum() / discount[: min(k, total)].sum(),
                len(pos) / total,
                1 / (1 + pos[0]) if len(pos) else 0,
                len(pos),
                cold[best[pos]].sum(),
                len(best),
                cold[best].sum(),
            )
        )
        i += size
    ndcg, recall, mrr, hits, cold_hits, slots, cold_slots = np.array(rows).T
    good = available & batch.labels
    return {
        "ndcg": float(ndcg.mean()),
        "precision": float(hits.mean() / k),
        "recall": float(recall.mean()),
        "mrr": float(mrr.mean()),
        "coverage": len(recommended) / n,
        "hits": int(hits.sum()),
        "hit_users": int((hits > 0).sum()),
        "hit_rate": float((hits > 0).mean()),
        "slots": int(slots.sum()),
        "candidates": int(available.sum()),
        "retrieved": int(good.sum()),
        "candidate_recall_micro": float(good.sum() / batch.truth.sum()),
        "cold_retrieved": int((good & cold).sum()),
        "cold_hits": int(cold_hits.sum()),
        "cold_slots": int(cold_slots.sum()),
    }, ndcg


def channel_ablations(batch, scores, n, k):
    return {
        name: measure(batch, scores, n, k, 15 ^ bit)[0]
        for name, bit in CHANNELS.items()
    }
