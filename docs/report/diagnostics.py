"""Run from repository root after preparing the temporal benchmark. No user data written."""

import json
from pathlib import Path

import numpy as np
from scipy import sparse

from recommender.training.item_knn import item_knn_scores, top_items

base = Path("artifacts/music4all-full-user-benchmark")
train, val, test = [
    sparse.load_npz(base / "prepared" / (s + ".npz")).tocsr()
    for s in ("train", "validation", "test")
]
assert not any(a.multiply(b).nnz for a, b in [(train, val), (train, test), (val, test)])
users = np.random.default_rng(42).permutation(np.flatnonzero(test.getnnz(axis=1)))
warm = train.getnnz(axis=0) > 0
mask = (train + val).tocsr()
hist = train.copy()
hist.data = np.log1p(hist.data)
all_items = np.ones(train.shape[1], dtype=bool)
dcg = 1 / np.log2(np.arange(2, 12))
sizes = test.getnnz(axis=1)[users]
print(
    "n / size percentiles / recall ceiling:",
    len(users),
    np.percentile(sizes, [0, 25, 50, 75, 100]),
    np.minimum(1, 10 / sizes).mean(),
)
print(
    "cold pairs / users with no warm target:",
    test[:, ~warm].nnz,
    (test[users][:, warm].getnnz(axis=1) == 0).sum(),
)
print(
    "train / val / test plays in matrices:",
    *[int(x.astype(float).sum()) for x in (train, val, test)],
)
counts = train.getnnz(axis=0)
print("tracks with one listener:", (counts == 1).sum())
for low, high in [(0, 0), (1, 4), (5, 19), (20, 99), (100, len(counts))]:
    select = (counts >= low) & (counts <= high)
    print(
        "minimum listeners / tracks / test pairs:",
        low,
        select.sum(),
        test[:, select].nnz,
    )
for source in ["prepared/genre.npz", "final_benchmark-tags.npz"]:
    x = sparse.load_npz(base / source)
    print(
        source,
        "nonempty rows / nonempty cold rows:",
        (x.getnnz(axis=1) > 0).sum(),
        (x[~warm].getnnz(axis=1) > 0).sum(),
    )
print("overlap validation and test users:", (val[users].getnnz(axis=1) > 0).sum())


def measure(sim):
    positive = sim.copy()
    positive.setdiag(0)
    positive.eliminate_zeros()
    print(
        "positive non-self edges / nonempty rows:",
        positive.nnz,
        (positive.getnnz(axis=1) > 0).sum(),
    )
    rows, union = [], set()
    for u in users:
        scores = item_knn_scores(hist[u], sim)
        ids = top_items(scores, all_items, mask[u].indices, 10)
        union.update(ids)
        target = test[u].indices
        pos = np.flatnonzero(np.isin(ids, target))
        rows.append(
            (
                len(ids),
                len(pos),
                len(pos) / len(target),
                dcg[pos].sum() / dcg[: len(target)].sum(),
                len(target),
                np.isfinite(scores[target]).sum(),
                len(hist[u].indices),
            )
        )
    n, h, r, d, m, a, _ = np.asarray(rows).T
    print(
        "positions, hits, distinct, short lists:",
        n.sum(),
        h.sum(),
        len(union),
        (n < 10).sum(),
    )
    print(
        "P / Recall / NDCG / hit-rate:",
        h.mean() / 10,
        r.mean(),
        d.mean(),
        (h > 0).mean(),
    )
    print(
        "histogram of hits / reachable pairs / users with no reachable target:",
        np.bincount(h.astype(int)),
        a.sum(),
        (a == 0).sum(),
    )
    for lo, hi in [(1, 50), (51, 200), (201, 10**8)]:
        sel = (m >= lo) & (m <= hi)
        print(
            "targets from",
            lo,
            ":",
            sel.sum(),
            int(h[sel].sum()),
            (h[sel] > 0).mean(),
            r[sel].mean(),
            d[sel].mean(),
        )
    return d


full = measure(sparse.load_npz(base / "final_benchmark-item-knn.npz").tocsr())
ref = json.loads((base / "final_benchmark.json").read_text())
assert np.isclose(
    full.mean(), ref["test"]["all"]["methods"]["item_knn"]["ndcg"], atol=1e-9
)
bundle = np.load("recommender/demo/item-knn-public.npz")
assert list(bundle["item_ids"]) == json.loads(
    (base / "prepared/item_ids.json").read_text()
)
public = sparse.csr_matrix(
    tuple(bundle["similarity_" + k] for k in ("data", "indices", "indptr")),
    shape=(len(warm), len(warm)),
)
delta = measure(public) - full
idx = np.random.default_rng(42).integers(0, len(delta), (2000, len(delta)))
print(
    "filtered minus full, 95% CI:",
    delta.mean(),
    np.quantile(delta[idx].mean(axis=1), [0.025, 0.975]),
)
