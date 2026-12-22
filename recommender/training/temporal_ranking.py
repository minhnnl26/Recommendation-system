"""Item-kNN candidate generation and temporal features for second-stage ranking."""

from dataclasses import dataclass

import numpy as np
from scipy import sparse

from item_knn import top_items

DAY = 86400
FEATURES = (
    "cosine",
    "recent_cosine",
    "cosine_squared",
    "recent_squared",
    "trend_weighted",
    "recent_share",
    "listeners",
    "listeners_180d",
    "listeners_30d",
    "trend_30d",
    "plays_per_listener",
    "days_since_first",
    "days_since_last",
    "artist_tracks",
    "artist_plays",
    "artist_recent",
    "artist_share",
    "album_tracks",
    "history_size",
    "days_inactive",
)


def artist_codes(item_ids, catalog):
    """Order-free equality codes. Never use an ID itself as a ranking feature."""
    artists, albums = [], []
    for track in item_ids:
        row = catalog[track]
        artist = row["artist"].strip().casefold() or track
        album = row["album"].strip().casefold() or track
        artists.append(artist)
        albums.append(artist + "\t" + album)
    return tuple(np.unique(col, return_inverse=True)[1] for col in (artists, albums))


def fit_neighbors(history, threads=4):
    from implicit.nearest_neighbours import CosineRecommender

    model = CosineRecommender(K=101, num_threads=threads)
    model.fit(history.sign(), show_progress=False)
    return model.similarity


@dataclass
class Snapshot:
    history: sparse.csr_matrix
    last: np.ndarray
    index: "ItemIndex"

    @classmethod
    def build(cls, events, shape, cutoff, codes, similarity=None):
        from temporal_context import counts

        x = counts(events, shape, cutoff)
        x.sort_indices()
        take = events["time"] < cutoff
        times = events["time"][take]
        items = events["track"][take]
        # Align the most recent timestamp with each (user, track) CSR entry.
        keys = events["listener"][take].astype(np.int64) * shape[1] + items
        pairs, inverse = np.unique(keys, return_inverse=True)
        if len(pairs) != x.nnz or not np.array_equal(pairs % shape[1], x.indices):
            raise ValueError("Timestamp alignment failed")
        last = np.zeros(x.nnz, dtype=np.int64)
        first = np.full(shape[1], cutoff, dtype=np.int64)
        np.maximum.at(last, inverse, times)
        np.minimum.at(first, items, times)
        if similarity is None:
            similarity = fit_neighbors(x)
        frequency = x.getnnz(axis=0)
        per_listener = x.sum(axis=0).A1 / np.maximum(1, frequency)

        def unique_in(days):
            return np.bincount(
                x.indices, last >= cutoff - days * DAY, minlength=shape[1]
            )

        last_item = np.zeros(shape[1], dtype=np.int64)
        np.maximum.at(last_item, x.indices, last)
        index = ItemIndex(
            similarity,
            first,
            cutoff,
            *codes,
            frequency,
            per_listener,
            unique_in(180),
            unique_in(30),
            last_item,
        )
        return cls(x, last, index)

    def candidates(self, user, excluded):
        start, end = self.history.indptr[user : user + 2]
        return self.index.shortlist(self.history[user], self.last[start:end], excluded)


@dataclass
class ItemIndex:
    """Only aggregate track statistics and item similarity, without listener rows."""

    similarity: sparse.csr_matrix
    first: np.ndarray
    cutoff: int
    artist: np.ndarray
    album: np.ndarray
    frequency: np.ndarray
    per_listener: np.ndarray
    recent: np.ndarray
    month: np.ndarray
    last_item: np.ndarray

    def __post_init__(self):
        self.all_items = np.ones(len(self.frequency), dtype=bool)
        self.squared = self.similarity.power(2)
        self.trend = (self.recent + 2) / (self.frequency + 10)
        self.artist_size = np.bincount(self.artist)

    def save(self, path, item_ids):
        np.savez_compressed(
            path,
            item_ids=item_ids,
            cutoff=self.cutoff,
            first=self.first,
            artist=self.artist,
            album=self.album,
            frequency=self.frequency,
            per_listener=self.per_listener,
            recent=self.recent,
            month=self.month,
            last_item=self.last_item,
        )

    @classmethod
    def load(cls, path, similarity):
        with np.load(path, allow_pickle=False) as bundle:
            arrays = dict(bundle)
        ids = arrays.pop("item_ids").tolist()
        cutoff = arrays.pop("cutoff").item()
        if similarity.shape != (len(ids), len(ids)) or any(
            v.shape != (len(ids),) for v in arrays.values()
        ):
            raise ValueError("Index dimensions do not match the catalog")
        return cls(similarity=similarity, cutoff=cutoff, **arrays), ids

    def shortlist(self, history, dates, excluded):
        scores, items, features, _ = self.with_candidates(history, dates, excluded, ())
        return scores, items, features

    def with_candidates(self, history, dates, excluded, extra):
        """Form a shortlist without exposing any future labels."""
        if len(dates) != history.nnz or not len(dates) or np.any(dates >= self.cutoff):
            raise ValueError(
                "Expected one timestamp strictly before cutoff per history item"
            )
        weights = history.copy()
        weights.data = np.log1p(weights.data)
        recent = weights.copy()
        recent.data *= 0.15 + 0.85 * np.exp2((dates - dates.max()) / (120 * DAY))
        base = (weights @ self.similarity).toarray().ravel()
        timed = (recent @ self.similarity).toarray().ravel()
        squared = (weights @ self.squared).toarray().ravel()
        timed_squared = (recent @ self.squared).toarray().ravel()
        rising = timed * np.sqrt(self.trend)
        scores = {
            "item_knn": base,
            "recent": timed,
            "squared": squared,
            "recent_trend": rising,
        }
        # Keep each method's best candidates, never pad with zero-score tracks.
        for values in scores.values():
            values[values <= 0] = -np.inf
        shortlist = np.unique(
            np.concatenate(
                [
                    top_items(values, self.all_items, excluded, 200)
                    for values in scores.values()
                ]
            )
        )
        original = shortlist
        if len(extra):
            shortlist = np.union1d(shortlist, extra)
            if np.intersect1d(shortlist, excluded).size:
                raise ValueError("A previously heard track entered the pool")
        ids = weights.indices
        a = self.artist[shortlist]

        def count(group, values=None):
            return np.bincount(
                group[ids], weights=values, minlength=len(self.all_items)
            )[group[shortlist]]

        artist_tracks = count(self.artist)
        features = np.column_stack(
            [
                base[shortlist],
                timed[shortlist],
                squared[shortlist],
                timed_squared[shortlist],
                rising[shortlist],
                self.trend[shortlist],
                self.frequency[shortlist],
                self.recent[shortlist],
                self.month[shortlist],
                (self.month[shortlist] + 1) / (self.recent[shortlist] + 6),
                self.per_listener[shortlist],
                (self.cutoff - self.first[shortlist]) / DAY,
                (self.cutoff - self.last_item[shortlist]) / DAY,
                artist_tracks,
                count(self.artist, weights.data),
                count(self.artist, recent.data),
                artist_tracks / self.artist_size[a],
                count(self.album),
                np.full(len(a), len(ids)),
                np.full(len(a), (self.cutoff - dates.max()) / DAY),
            ]
        )
        # No positive kNN edge for some candidates supplied by other sources.
        features[:, :5][np.isneginf(features[:, :5])] = 0
        features[self.frequency[shortlist] == 0, 12] = 0
        if not np.isfinite(features).all():
            raise ValueError("Invalid candidate feature")
        return scores, shortlist, features.astype(np.float32), original


@dataclass
class TreeScores:
    """Numerical splits only, with a portable, pickle-free scoring representation."""

    offset: float
    nodes: np.ndarray

    @classmethod
    def from_estimator(cls, estimator):
        # scikit-learn 1.5.2. Reject future incompatible layouts explicitly.
        parts = []
        for predictors in estimator._predictors:
            if len(predictors) != 1 or predictors[0].nodes["is_categorical"].any():
                raise ValueError("Expected binary trees with numeric splits")
            n = predictors[0].nodes
            here = np.arange(len(n))
            parts.append(
                np.column_stack(
                    [
                        n["feature_idx"],
                        n["num_threshold"],
                        np.where(n["is_leaf"], here, n["left"]),
                        np.where(n["is_leaf"], here, n["right"]),
                        n["value"],
                    ]
                )
            )
        size = max(len(tree) for tree in parts)
        nodes = np.zeros((len(parts), size, 5))
        for i, tree in enumerate(parts):
            nodes[i, : len(tree)] = tree
        return cls(estimator._baseline_prediction.item(), nodes)

    def save(self, path):
        np.savez_compressed(
            path, offset=self.offset, nodes=self.nodes, features=FEATURES
        )

    @classmethod
    def load(cls, path):
        with np.load(path, allow_pickle=False) as a:
            if tuple(a["features"]) != FEATURES:
                raise ValueError("Wrong feature order")
            return cls(a["offset"].item(), a["nodes"])

    def predict(self, features):
        if not np.isfinite(features).all():
            raise ValueError("Non-finite feature")
        rows = np.arange(len(features))[:, None]
        trees = np.arange(len(self.nodes))
        current = np.zeros((len(features), len(trees)), dtype=np.int32)
        for _ in range(self.nodes.shape[1]):
            idx, threshold, left, right, value = self.nodes[trees, current].transpose(
                2, 0, 1
            )
            if np.array_equal(left, right):
                return self.offset + value.sum(axis=1)
            current = np.where(
                features[rows, idx.astype(int)] <= threshold, left, right
            ).astype(int)
        raise ValueError("Malformed tree")
