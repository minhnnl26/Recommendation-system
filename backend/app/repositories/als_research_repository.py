"""Serve a completed Music4All training run through the research API."""

import hashlib
import json
import math
from pathlib import Path

from app.repositories.research_repository import public_track

SERVING_FILES = (
    "config.json",
    "model/als.npz",
    "prepared/manifest.json",
    "prepared/catalog.json",
    "prepared/item_ids.json",
    "prepared/user_ids.json",
    "prepared/genre_names.json",
    "prepared/genre.npz",
    "prepared/train.npz",
)


class AlsResearchStore:
    model = "implicit-als-genre-hybrid-v1"

    def __init__(self, run: Path):
        import numpy as np
        from recommender.training.predict import Recommender

        manifest_bytes = (run / "artifact_manifest.json").read_bytes()
        manifest = json.loads(manifest_bytes)
        if manifest["model"] != self.model:
            raise ValueError("Unsupported recommender model")
        for relative in SERVING_FILES:
            digest = hashlib.sha256()
            with (run / relative).open("rb") as stream:
                while chunk := stream.read(1024 * 1024):
                    digest.update(chunk)
            if digest.hexdigest() != manifest["files"][relative]:
                raise ValueError(f"Artifact checksum mismatch: {relative}")
        prepared = json.loads((run / "prepared/manifest.json").read_text())
        if prepared["schema_version"] != 1:
            raise ValueError("Unsupported prepared dataset version")
        predictor = Recommender(run)
        train, genre = predictor.train, predictor.genre
        user_count, item_count = len(predictor.users), len(predictor.items)
        factors = predictor.config["factors"]
        if (
            predictor.config != manifest["config"]
            or (user_count, item_count)
            != (prepared["training_users"], prepared["catalog_tracks"])
            or train.shape != (user_count, item_count)
            or genre.shape != (item_count, len(predictor.genres))
            or train.nnz != prepared["pairs"]["train"]
            or len(predictor.item_indices) != item_count
            or len(predictor.user_indices) != user_count
            or set(predictor.items) != predictor.catalog.keys()
            or predictor.model.user_factors.shape != (user_count, factors)
            or predictor.model.item_factors.shape != (item_count, factors)
        ):
            raise ValueError("Mismatched model, catalog, or train matrix")
        if not all(
            np.isfinite(array).all()
            for array in (
                train.data,
                genre.data,
                predictor.model.user_factors,
                predictor.model.item_factors,
            )
        ):
            raise ValueError("Nonfinite serving artifact")
        weights = predictor.config["hybrid_weights"]
        if set(weights) != {"als", "content", "popularity"} or (
            not all(
                math.isfinite(weight) and weight >= 0 for weight in weights.values()
            )
            or sum(weights.values()) <= 0
        ):
            raise ValueError("Invalid hybrid weights")
        self.predictor = predictor
        self.user_ids = predictor.users
        self.genres = predictor.genres
        self.model_version = (
            f"{self.model}:{hashlib.sha256(manifest_bytes).hexdigest()[:16]}"
        )
        self.metadata = {
            "tracks": item_count,
            "users": user_count,
            "train_pairs": train.nnz,
            "catalog_source": prepared["catalog_source"],
            "split": prepared["split"]["kind"],
        }
        predictor.model.num_threads = 1
        self.tracks = {}
        for index, item in enumerate(predictor.items):
            track = predictor.catalog[item]
            start, end = genre.indptr[index : index + 2]
            self.tracks[item] = {
                **track,
                "id": item,
                "display_name": track.get("title") or f"Track {item}",
                "features": {
                    self.genres[column]: float(value)
                    for column, value in zip(
                        genre.indices[start:end], genre.data[start:end]
                    )
                },
                "tags": [],
                "plays": int(predictor.popularity[index]),
            }

    def history_size(self, user_id: str) -> int:
        index = self.predictor.user_indices[user_id]
        offsets = self.predictor.train.indptr
        return int(offsets[index + 1] - offsets[index])

    def history(self, user_id: str) -> dict[str, int] | None:
        index = self.predictor.user_indices.get(user_id)
        if index is None:
            return None
        row = self.predictor.train[index]
        return {
            self.predictor.items[column]: int(value)
            for column, value in zip(row.indices, row.data)
        }

    def public_track(self, item: str) -> dict:
        return public_track(self.tracks[item])

    def rank(self, user_id, genres, recent, limit):
        rows = []
        keys = {
            "als": "collaborative",
            "content": "content",
            "popularity": "popularity",
        }
        for row in self.predictor.recommend(user_id, genres, recent, limit):
            components = row["components"]
            weights = row["weights"]
            reason = max(weights, key=lambda name: weights[name] * components[name])
            rows.append(
                {
                    "track_id": row["track_id"],
                    "score": row["score"],
                    "components": {
                        label: components[key] for key, label in keys.items()
                    },
                    "reason": keys[reason],
                }
            )
        return rows
