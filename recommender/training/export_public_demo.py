"""Publish a small Item-kNN graph for a track-based demo, with no user histories."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy import sparse

from data_utils import sha256, write_json

STYLES = {
    "Hip-hop": "hip hop",
    "Rock": "alternative rock",
    "Indie Folk": "folk rock",
    "Electronic": "electronic",
    "Jazz": "jazz",
    "Metal": "power metal",
}
MIN_SHARED_LISTENERS = 5


def export(run: Path, report_path: Path) -> dict:
    report = json.loads(report_path.read_text())
    if report["chosen_by_validation_ndcg"] != "item_knn":
        raise ValueError("Expected a benchmark that selected Item-kNN")
    artifact = report["item_knn_artifact"]
    prepared = run / "prepared"
    model_path = report_path.with_name(artifact["filename"])
    checks = {model_path: artifact["sha256"]}
    checks.update(
        (prepared / name, artifact["prepared_files"][name])
        for name in ("item_ids.json", "train.npz")
    )
    for path, digest in checks.items():
        if sha256(path) != digest:
            raise ValueError(f"Artifact checksum mismatch: {path.name}")
    ids = json.loads((prepared / "item_ids.json").read_text())
    genres = json.loads((prepared / "genre_names.json").read_text())
    train = sparse.load_npz(prepared / "train.npz")
    feature = sparse.load_npz(prepared / "genre.npz").tocsr()
    model = sparse.load_npz(model_path).tocsr()
    plays = np.asarray(train.sum(axis=0)).ravel()
    binary = train.tocsc()
    binary.data.fill(1)
    seed_map, graph = {}, {}

    def describe(index):
        row = feature[index]
        labels = [genres[column] for column in row.indices[np.argsort(-row.data)[:3]]]
        return {"id": ids[index], "genres": labels}

    for style, genre in STYLES.items():
        candidates = feature[:, genres.index(genre)].nonzero()[0]
        candidates = candidates[np.lexsort((candidates, -plays[candidates]))]
        anchor_ids = []
        for index in candidates:
            if ids[index] in graph:
                continue
            neighbors = model[index]
            support = (
                (binary[:, index].T @ binary[:, neighbors.indices]).toarray().ravel()
            )
            supported = (
                (neighbors.indices != index)
                & (support >= MIN_SHARED_LISTENERS)
                & (neighbors.data > 0)
            )
            available = np.flatnonzero(supported)
            if len(available) < 12:
                continue
            ordered = available[
                np.lexsort((neighbors.indices[available], -neighbors.data[available]))
            ][:24]
            graph[ids[index]] = [
                {
                    **describe(neighbors.indices[n]),
                    "similarity": round(float(neighbors.data[n]), 6),
                    "listeners": int(support[n]),
                }
                for n in ordered
            ]
            anchor_ids.append(describe(index))
            if len(anchor_ids) == 2:
                break
        if len(anchor_ids) != 2:
            raise ValueError(f"Unable to find enough supported neighbors for {style}")
        seed_map[style] = anchor_ids

    popular = np.lexsort((np.arange(len(ids)), -plays))[:24]
    sampling = report["data"]["split"].get("user_sampling") or {}
    cold = report["test"]["cold"]
    cold_method = report.get("cold_chosen_by_validation_ndcg")
    return {
        "model": "Item-kNN",
        "version": artifact["sha256"][:12],
        "sourceEvents": report["data"]["source_rows"],
        "populationEvents": sampling.get("population_source_rows"),
        "sampledUsers": sampling.get("sampled_users"),
        "catalogSize": report["data"]["catalog_tracks"],
        "minimumSharedListeners": MIN_SHARED_LISTENERS,
        "testUsers": report["test"]["all"]["evaluated_users"],
        "benchmarks": {
            name: {key: round(metrics[key], 5) for key in ("ndcg", "recall")}
            for name, metrics in report["test"]["all"]["methods"].items()
        },
        "coldTest": {
            "method": cold_method,
            "users": cold["evaluated_users"],
            "candidates": report["cold_candidates"],
            "ndcg": cold["methods"][cold_method]["ndcg"] if cold_method else None,
            "randomNdcg": cold["methods"]["random"]["ndcg"],
        },
        "styles": seed_map,
        "neighbors": graph,
        "popular": [describe(index) for index in popular],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_json(args.output, export(args.run, args.report))
