"""Persist and score a temporal benchmark without requiring implicit at inference."""

import json
import shutil
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy import sparse

from data_utils import sha256, write_json
from item_knn import content_scores, item_knn_scores


def save_components(output, prepared, als, bpr, popularity, weights):
    """Keep relative filenames so the report and models can move together."""
    files = {}
    for name, model in (("als", als), ("bpr", bpr)):
        path = output.with_name(f"{output.stem}-{name}.npz")
        model.save(str(path))
        files[name] = path
    for key, filename in (("genre", "genre.npz"), ("items", "item_ids.json")):
        path = output.with_name(f"{output.stem}-{filename}")
        shutil.copyfile(prepared / filename, path)
        files[key] = path
    path = output.with_name(f"{output.stem}-ranking.npz")
    np.savez_compressed(
        path, popularity=popularity, warm_indices=np.flatnonzero(popularity > 0)
    )
    files["ranking"] = path
    for feature in ("genre", "tags"):
        name = f"hybrid_{feature}"
        path = output.with_name(f"{output.stem}-{name}.json")
        write_json(path, {"content": feature, "weights": weights})
        files[name] = path
    return {
        "version": 1,
        "files": {
            k: {"filename": f.name, "sha256": sha256(f)} for k, f in files.items()
        },
        "test_sha256": sha256(prepared / "test.npz"),
    }


@dataclass
class Factors:
    user_factors: np.ndarray
    item_factors: np.ndarray

    @classmethod
    def read(cls, path, users, items):
        with np.load(path, allow_pickle=False) as data:
            u, i = data["user_factors"], data["item_factors"]
        if u.ndim != 2 or len(u) != users or i.shape != (items, u.shape[1]):
            raise ValueError(f"Incompatible factor shapes in {path.name}")
        if not np.isfinite(u).all() or not np.isfinite(i).all():
            raise ValueError(f"Non-finite factors in {path.name}")
        return cls(u, i)


def checked_file(directory, record):
    name = record["filename"]
    if not name or Path(name).name != name:
        raise ValueError("Expected an artifact filename")
    path = directory / name
    if sha256(path) != record["sha256"]:
        raise ValueError(f"Artifact checksum mismatch: {name}")
    return path


@dataclass
class TemporalModels:
    als: Factors
    bpr: Factors
    similarity: sparse.csr_matrix
    genre: sparse.csr_matrix
    tags: sparse.csr_matrix
    popularity: np.ndarray
    warm: np.ndarray
    weights: dict

    @classmethod
    def load(cls, report_path):
        report_path = Path(report_path)
        report = json.loads(report_path.read_text(encoding="utf-8"))
        manifest = report.get("inference")
        if not manifest or manifest["version"] != 1:
            raise ValueError("This benchmark has no supported inference bundle")
        files = {
            name: checked_file(report_path.parent, record)
            for name, record in manifest["files"].items()
        }
        knn = report["item_knn_artifact"]
        cold = report["cold_content_artifact"]
        if (
            manifest["files"]["items"]["sha256"]
            != knn["prepared_files"]["item_ids.json"]
        ):
            raise ValueError("Item mapping differs from the training split")
        if manifest["files"]["genre"]["sha256"] != cold["genre_sha256"]:
            raise ValueError("Genre features differ from the training split")
        ids = json.loads(files["items"].read_text(encoding="utf-8"))
        n = len(ids)
        users = report["data"]["training_users"]
        with np.load(files["ranking"], allow_pickle=False) as data:
            popularity, indices = data["popularity"], data["warm_indices"]
        warm = popularity > 0
        if (
            n != report["data"]["catalog_tracks"]
            or len(set(ids)) != n
            or popularity.shape != (n,)
            or not np.isfinite(popularity).all()
            or not np.array_equal(indices, np.flatnonzero(warm))
        ):
            raise ValueError("Invalid catalog or warm item order")
        weights = report["config"]["hybrid_weights"]
        for feature in ("genre", "tags"):
            recipe = json.loads(files[f"hybrid_{feature}"].read_text(encoding="utf-8"))
            if recipe != {"content": feature, "weights": weights}:
                raise ValueError(f"Inconsistent hybrid recipe: {feature}")
        sim = sparse.load_npz(checked_file(report_path.parent, knn)).tocsr()
        genre = sparse.load_npz(files["genre"]).tocsr()
        tags = sparse.load_npz(checked_file(report_path.parent, cold)).tocsr()
        if sim.shape != (n, n) or genre.shape[0] != n or tags.shape[0] != n:
            raise ValueError("Feature or similarity matrix has wrong dimensions")
        return cls(
            Factors.read(files["als"], users, n),
            Factors.read(files["bpr"], users, len(indices)),
            sim,
            genre,
            tags,
            popularity,
            warm,
            weights,
        ), ids

    def score(self, user, weighted_history):
        """Use the same log1p-weighted history and normalization as the benchmark."""
        if not 0 <= user < self.als.user_factors.shape[0]:
            raise ValueError("Unknown user row")
        als_score = np.maximum(self.als.item_factors @ self.als.user_factors[user], 0)
        als_score[~self.warm] = 0
        als_score /= max(float(als_score.max()), 1e-12)
        common = (
            self.weights["als"] * als_score
            + self.weights["popularity"] * self.popularity
        )
        bpr_score = np.full(len(self.warm), -np.inf, dtype=np.float32)
        # implicit BPR includes its bias as the final coordinate in both matrices.
        bpr_score[self.warm] = self.bpr.item_factors @ self.bpr.user_factors[user]
        scores = {
            "popularity": np.where(self.warm, self.popularity, -np.inf),
            "item_knn": item_knn_scores(weighted_history, self.similarity),
            "bpr": bpr_score,
            "als": np.where(self.warm, als_score, -np.inf),
        }
        for name, features in (("genre", self.genre), ("tags", self.tags)):
            content = content_scores(weighted_history, features)
            scores[f"content_{name}"] = np.where(content > 0, content, -np.inf)
            scores[f"hybrid_{name}"] = np.where(
                common + content > 0,
                common + self.weights["content"] * content,
                -np.inf,
            )
        return scores
