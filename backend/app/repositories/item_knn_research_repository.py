"""Serve the complete, checksum-verified Item-kNN benchmark locally."""

import json
from pathlib import Path

from app.repositories.research_repository import public_track


class ItemKnnResearchStore:
    model = "music4all-benchmark-item-knn"

    def __init__(
        self,
        report_path: Path,
        metadata_root: Path | None = None,
        *,
        catalog_only: bool = False,
    ):
        if catalog_only:
            self._load_catalog_bundle(report_path)
        else:
            self._load_benchmark(report_path)
        self._index_catalog(metadata_root)

    def _load_benchmark(self, report_path: Path):
        import numpy as np
        from scipy import sparse

        from recommender.training.data_utils import sha256

        report = json.loads(report_path.read_text())
        prepared = report_path.parent / "prepared"
        artifact = report["item_knn_artifact"]
        similarity_path = report_path.with_name(artifact["filename"])
        checks = {similarity_path: artifact["sha256"]}
        for name in ("item_ids.json", "user_ids.json", "train.npz", "validation.npz"):
            checks[prepared / name] = artifact["prepared_files"][name]
        cold = report.get("cold_content_artifact")
        if cold:
            tags_path = report_path.with_name(cold["filename"])
            checks[tags_path] = cold["sha256"]
            checks[prepared / "genre.npz"] = cold["genre_sha256"]
        for path, expected in checks.items():
            if sha256(path) != expected:
                raise ValueError(f"Artifact checksum mismatch: {path.name}")

        self.item_ids = json.loads((prepared / "item_ids.json").read_text())
        self.user_ids = json.loads((prepared / "user_ids.json").read_text())
        self.genres = json.loads((prepared / "genre_names.json").read_text())
        self.train = sparse.load_npz(prepared / "train.npz").tocsr()
        self.validation = sparse.load_npz(prepared / "validation.npz").tocsr()
        self.genre = sparse.load_npz(prepared / "genre.npz").tocsr()
        self.similarity = sparse.load_npz(similarity_path).tocsr()
        self.tags = sparse.load_npz(tags_path).tocsr() if cold else None
        self.cold_method = (
            report.get("cold_chosen_by_validation_ndcg") if cold else None
        )
        self.plays = np.asarray(self.train.sum(axis=0)).ravel()
        self.warm = self.plays > 0
        self.model_version = artifact["sha256"][:16]

    def _load_catalog_bundle(self, bundle_path: Path):
        import numpy as np
        from scipy import sparse

        with np.load(bundle_path, allow_pickle=False) as bundle:
            self.item_ids = bundle["item_ids"].tolist()
            self.genres = bundle["genre_names"].tolist()
            self.plays = bundle["plays"]
            self.warm = bundle["warm"]
            self.model_version = bundle["model_version"].item()
            self.minimum_shared_listeners = bundle["minimum_shared_listeners"].item()
            items = len(self.item_ids)
            self.genre, self.similarity = (
                sparse.csr_matrix(
                    tuple(
                        bundle[f"{name}_{attr}"]
                        for attr in ("data", "indices", "indptr")
                    ),
                    shape=(items, columns),
                )
                for name, columns in (
                    ("genre", len(self.genres)),
                    ("similarity", items),
                )
            )
        self.user_ids = []
        self.train = self.validation = sparse.csr_matrix((0, items), dtype=np.float32)
        self.tags = None
        self.cold_method = "content_genre"

    def _index_catalog(self, metadata_root: Path | None):
        from recommender.training.data_utils import read_catalog

        users, items = len(self.user_ids), len(self.item_ids)
        self.user_index = {user: index for index, user in enumerate(self.user_ids)}
        self.item_index = {item: index for index, item in enumerate(self.item_ids)}
        if (
            self.train.shape != (users, items)
            or self.validation.shape != self.train.shape
            or self.similarity.shape != (items, items)
            or self.genre.shape != (items, len(self.genres))
            or self.plays.shape != (items,)
            or self.warm.shape != (items,)
            or (self.tags is not None and self.tags.shape[0] != items)
            or len(self.item_index) != items
            or len(self.user_index) != users
        ):
            raise ValueError("Incompatible Item-kNN artifact and catalog")
        catalog = read_catalog(metadata_root) if metadata_root else {}
        if metadata_root and not set(self.item_ids) & catalog.keys():
            raise ValueError("Track metadata does not match the benchmark catalog")
        self.tracks = {}
        for index, item in enumerate(self.item_ids):
            data = catalog.get(item, {})
            start, end = self.genre.indptr[index : index + 2]
            self.tracks[item] = {
                **data,
                "id": item,
                "display_name": data.get("title") or f"Track {item}",
                "features": {
                    self.genres[column]: float(value)
                    for column, value in zip(
                        self.genre.indices[start:end], self.genre.data[start:end]
                    )
                },
                "tags": [],
                "plays": int(self.plays[index]),
            }
        self.metadata = {
            "tracks": items,
            "users": users,
            "train_pairs": self.train.nnz,
            "named_tracks": sum(item in catalog for item in self.item_ids),
            "cold_method": self.cold_method,
        }
        if hasattr(self, "minimum_shared_listeners"):
            self.metadata["minimum_shared_listeners"] = self.minimum_shared_listeners

    def history(self, user_id: str) -> dict[str, int] | None:
        index = self.user_index.get(user_id)
        if index is None:
            return None
        row = self.train[index]
        return {
            self.item_ids[item]: int(plays)
            for item, plays in zip(row.indices, row.data)
        }

    def history_size(self, user_id: str) -> int:
        index = self.user_index[user_id]
        return int(self.train.indptr[index + 1] - self.train.indptr[index])

    def public_track(self, item: str) -> dict:
        return public_track(self.tracks[item])

    def rank(self, user_id, genres, recent, limit, *, cold_only=False):
        import numpy as np
        from scipy import sparse

        from recommender.training.item_knn import (
            cold_content_scores,
            content_scores,
            item_knn_scores,
            top_items,
        )

        selected = [self.item_index[item] for item in recent]
        profile = sparse.csr_matrix(
            (
                np.ones(len(selected), dtype=np.float32),
                (np.zeros(len(selected), dtype=np.int32), selected),
            ),
            shape=(1, len(self.item_ids)),
        )
        excluded = np.asarray(selected, dtype=np.int32)
        if user_id is not None:
            user = self.user_index[user_id]
            history = self.train[user].astype(np.float32, copy=True)
            history.data = np.log1p(history.data)
            profile = profile + history
            excluded = np.union1d(
                excluded, np.union1d(history.indices, self.validation[user].indices)
            )
        candidates = (
            ~self.warm if cold_only else np.ones(len(self.item_ids), dtype=bool)
        )
        if genres:
            genre_columns = [self.genres.index(genre) for genre in genres]
            candidates = candidates & (self.genre[:, genre_columns].getnnz(axis=1) > 0)

        if cold_only:
            if not self.cold_method:
                return []
            reason = "content"
            genre_scores = content_scores(profile, self.genre)
            if self.cold_method == "content_genre":
                maximum = max(float(genre_scores[~self.warm].max(initial=0)), 1e-12)
                scores = np.where(genre_scores > 0, genre_scores / maximum, -np.inf)
            elif self.tags is not None:
                scores = cold_content_scores(
                    genre_scores, content_scores(profile, self.tags), ~self.warm
                )[self.cold_method]
            else:
                return []
        elif profile.nnz:
            reason = "collaborative"
            scores = item_knn_scores(profile, self.similarity)
        else:
            reason = "popularity"
            scores = np.where(self.plays > 0, np.log1p(self.plays), -np.inf)

        ranked = top_items(scores, candidates, excluded, limit)
        if reason == "collaborative" and not len(ranked):
            reason = "content"
            genre_scores = content_scores(profile, self.genre)
            scores = np.where(genre_scores > 0, genre_scores, -np.inf)
            ranked = top_items(scores, candidates, excluded, limit)
        rows = []
        for item in ranked:
            score = float(scores[item])
            evidence = []
            if reason == "collaborative":
                contributions = profile.multiply(self.similarity[:, item].T).tocsr()
                order = np.lexsort((contributions.indices, -contributions.data))[:3]
                evidence = [
                    {
                        "track_id": self.item_ids[contributions.indices[i]],
                        "title": self.tracks[self.item_ids[contributions.indices[i]]][
                            "display_name"
                        ],
                        "contribution": float(contributions.data[i]),
                    }
                    for i in order
                    if contributions.data[i] > 0
                ]
            rows.append(
                {
                    "track_id": self.item_ids[item],
                    "score": score,
                    "components": {
                        label: score if reason == label else 0.0
                        for label in ("collaborative", "content", "popularity")
                    },
                    "reason": reason,
                    "evidence": evidence,
                }
            )
        return rows
