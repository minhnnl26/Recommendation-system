"""Shared evaluation for training and offline verification of saved models."""

import numpy as np

from item_knn import top_items


def evaluate(target, users, score_user, candidates, seen, k):
    sums, recommended, user_ndcg = {}, {}, {}
    discount = 1 / np.log2(np.arange(2, k + 2))
    for user in users:
        truth = target[user].indices
        ideal = discount[: min(len(truth), k)].sum()
        for method, scores in score_user(user).items():
            top = top_items(scores, candidates, seen[user].indices, k)
            hits = np.isin(top, truth, assume_unique=True)
            positions = np.flatnonzero(hits)
            ndcg = discount[positions].sum() / ideal
            user_ndcg.setdefault(method, []).append(ndcg)
            sums.setdefault(method, np.zeros(4))[:] += (
                hits.sum() / len(truth),
                ndcg,
                1 / (positions[0] + 1) if len(positions) else 0,
                hits.sum() / k,
            )
            recommended.setdefault(method, set()).update(top.tolist())
    metrics = {
        method: {
            **dict(
                zip(
                    ("recall", "ndcg", "mrr", "precision"),
                    (totals / len(users)).tolist(),
                )
            ),
            "coverage": len(recommended[method]) / int(candidates.sum()),
        }
        for method, totals in sums.items()
    }
    return metrics, user_ndcg


def paired_interval(scores, left, right, seed):
    if left not in scores or right not in scores:
        return None
    differences = np.asarray(scores[left]) - np.asarray(scores[right])
    rng = np.random.default_rng(seed)
    resamples = rng.integers(0, len(differences), size=(2000, len(differences)))
    lower, upper = np.quantile(differences[resamples].mean(axis=1), [0.025, 0.975])
    return {"mean": differences.mean(), "lower_95": lower, "upper_95": upper}


def evaluation_users(target, seed, limit):
    eligible = np.flatnonzero(target.getnnz(axis=1) > 0)
    return len(eligible), np.random.default_rng(seed).permutation(eligible)[:limit]
