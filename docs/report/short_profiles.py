"""Controlled profile truncation with the shared graph and fixed evaluation masks.
Run with the training environment from the repository root. No individual history is exported.
"""

import json
from pathlib import Path

import numpy as np
from scipy import sparse

from recommender.training.item_knn import content_scores, item_knn_scores, top_items

base = Path("artifacts/music4all-full-user-benchmark/prepared")
train, val, test = [
    sparse.load_npz(base / (s + ".npz")).tocsr()
    for s in ("train", "validation", "test")
]
train.sort_indices()
seen = (train + val).tocsr()
users = np.flatnonzero(test.getnnz(axis=1))
bundle = np.load("recommender/demo/item-knn-public.npz")
ids = json.loads((base / "item_ids.json").read_text())
assert list(bundle["item_ids"]) == ids


def matrix(prefix, n):
    return sparse.csr_matrix(
        tuple(bundle[prefix + "_" + key] for key in ("data", "indices", "indptr")),
        shape=(len(ids), n),
    )


sim = matrix("similarity", len(ids))
genre = matrix("genre", len(bundle["genre_names"]))
allowed = np.ones(len(ids), dtype=bool)
discount = 1 / np.log2(np.arange(2, 12))
print(
    "train history percentiles",
    np.percentile(train[users].getnnz(axis=1), [0, 25, 50, 75, 100]),
)
res = {n: [] for n in (1, 3, 5)}
for seed in range(42, 52):
    rng = np.random.default_rng(seed)
    temp = {n: [] for n in res}
    for u in users:
        picks = rng.choice(train[u].indices, 5, replace=False)
        truth = test[u].indices
        for n in res:
            v = sparse.csr_matrix(
                (np.ones(n, np.float32), (np.zeros(n, int), picks[:n])),
                shape=(1, len(ids)),
            )
            scores = item_knn_scores(v, sim)
            top = top_items(scores, allowed, seen[u].indices, 10)
            fallback = len(top) == 0
            if fallback:
                scores = content_scores(v, genre)
                top = top_items(
                    np.where(scores > 0, scores, -np.inf), allowed, seen[u].indices, 10
                )
            hits = np.flatnonzero(np.isin(top, truth))
            temp[n].append(
                [
                    discount[hits].sum() / discount[: len(truth)].sum(),
                    len(hits) > 0,
                    len(hits) / 10,
                    fallback,
                    len(top) < 10,
                ]
            )
    for n, records in res.items():
        records.append(np.mean(temp[n], axis=0))
print("n / NDCG / Hit Rate / Precision / fallback / shorter than 10 / NDCG range")
for n, values in res.items():
    print(
        n, np.mean(values, axis=0), np.min(values, axis=0)[0], np.max(values, axis=0)[0]
    )


def one(i):
    return sparse.csr_matrix(
        ([1.0], ([0], [ids.index(i)])), shape=(1, len(ids)), dtype=np.float32
    )


i, j = (ids.index(x) for x in ("WMPyZbE6EvI5f4wF", "aUK9S7VD2EMvvqXt"))
print(
    "Shake It Off, Style, shared listeners",
    train[:, i].nnz,
    train[:, j].nnz,
    train[:, i].multiply(train[:, j]).nnz,
)
for vec in [one(ids[i]), one(ids[i]) + one(ids[j])]:
    scores = item_knn_scores(vec, sim)
    top = top_items(scores, allowed, vec.indices, 5)
    print("ranking", [(ids[k], float(scores[k])) for k in top])
v = one("09OveAcM2Xu5xSzN")
scores = content_scores(v, genre)
scores[v.indices] = 0
print(
    "Radiohead: positive scores, top score, ties",
    (scores > 0).sum(),
    scores.max(),
    (scores == scores.max()).sum(),
)
