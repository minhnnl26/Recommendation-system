"""Union of four retrieval channels. No target data is accepted by retrieve()."""

from dataclasses import dataclass

import numpy as np

from item_knn import content_scores, top_items
from temporal_ranking import DAY, FEATURES

CHANNELS = {"knn": 1, "als": 2, "content": 4, "trending": 8}
COLUMNS = FEATURES + (
    "als",
    "genre",
    "recent_genre",
    "artist_affinity",
    "artist_recency",
    "artist_listeners",
    "artist_momentum",
    "trend_score",
    "listeners_per_day",
    "recent_fraction",
    "item_vs_artist",
    "recent_artist_share",
)


def retrieve(index, history, dates, als, genre):
    excluded = history.indices
    if (
        history.shape != (1, len(index.frequency))
        or len(dates) != history.nnz
        or not history.nnz
    ):
        raise ValueError("Expected one dated profile")
    weights = history.copy()
    weights.data = np.log1p(weights.data)
    recent = weights.copy()
    recent.data *= np.exp2((dates - dates.max()) / (60 * DAY))
    taste = content_scores(weights, genre)
    new_taste = content_scores(recent, genre)
    artist = index.artist

    def totals(vals):
        return np.bincount(
            artist[excluded], weights=vals, minlength=len(index.artist_size)
        )

    a = totals(weights.data) / weights.data.sum()
    a_recent = totals(recent.data) / recent.data.sum()
    profile = 0.5 * (a + a_recent)
    affinity = profile[artist] / np.sqrt(index.artist_size[artist])
    content = (taste + new_taste) * 0.5
    # Retrieve both genre neighbors and previously unheard songs by familiar artists.
    artist_score = affinity * (0.2 + content)
    trend = (index.month + 0.2 * index.recent) * np.sqrt(index.trend)

    def best(values, n):
        return top_items(values, values > 0, excluded, n)

    channels = {
        2: best(np.where(index.frequency > 0, als, 0), 150),
        4: np.union1d(best(content, 100), best(artist_score, 100)),
        8: best(trend, 150),
    }
    extra = np.concatenate(list(channels.values()))
    _, items, x, channels[1] = index.with_candidates(history, dates, excluded, extra)
    flags = np.zeros(len(items), dtype=np.uint8)
    for bit, track_ids in channels.items():
        flags[np.searchsorted(items, track_ids)] |= bit
    support = np.bincount(artist, weights=index.frequency)
    momentum = np.bincount(artist, weights=index.recent)
    ar = artist[items]
    f = index.frequency[items]
    r = index.recent[items]
    more = np.column_stack(
        [
            als[items],
            taste[items],
            new_taste[items],
            affinity[items],
            a_recent[ar],
            support[ar],
            (momentum[ar] + 2) / (support[ar] + 10),
            trend[items],
            f / (7 + x[:, 11]),
            r / np.maximum(1, f),
            f / np.maximum(1, support[ar]),
            r / np.maximum(1, momentum[ar]),
        ]
    )
    matrix = np.column_stack([x, more]).astype(np.float32)
    if not np.isfinite(matrix).all() or not flags.all():
        raise ValueError("Invalid feature matrix")
    return items, matrix, flags


@dataclass
class Batch:
    features: np.ndarray
    items: np.ndarray
    flags: np.ndarray
    labels: np.ndarray
    groups: np.ndarray
    truth: np.ndarray
    cold: np.ndarray

    def save(self, path):
        np.savez(path, **vars(self))

    @classmethod
    def read(cls, path):
        with np.load(path, allow_pickle=False) as d:
            return cls(**dict(d))


def make_batch(snapshot, factors, genre, target, users):
    x = snapshot.history
    if x.shape != target.shape or x.multiply(target).nnz:
        raise ValueError("Target must only contain newly heard tracks")
    rows = []
    for u in users:
        i, j = x.indptr[u : u + 2]
        als = factors.item_factors @ factors.user_factors[u]
        ids, features, flags = retrieve(
            snapshot.index, x[u], snapshot.last[i:j], als, genre
        )
        truth = target[u].indices
        labels = np.isin(ids, truth, assume_unique=True)
        cold = int((snapshot.index.frequency[truth] == 0).sum())
        rows.append((features, ids, flags, labels, len(ids), len(truth), cold))
    return Batch(
        *(
            np.concatenate(part) if idx < 4 else np.asarray(part, dtype=np.int32)
            for idx, part in enumerate(zip(*rows, strict=True))
        )
    )
