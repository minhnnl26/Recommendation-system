"""Run the refreshed temporal reranker with a synthetic listening history."""

import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np
from scipy import sparse

from data_utils import read_catalog, sha256
from item_knn import top_items
from temporal_ranking import DAY, ItemIndex, TreeScores


def load_bundle(path):
    selection = json.loads((path / "selection.json").read_text(encoding="utf-8"))
    results = json.loads((path / "test_results.json").read_text(encoding="utf-8"))
    if results["method"] != "rerank" or selection["validation"]["selected"] != "rerank":
        raise ValueError("Expected the tree reranker")
    files = {
        "selection.json": results["selection_sha256"],
        "refreshed-knn.npz": results["refreshed_knn_sha256"],
        "item-stats.npz": results["stats_sha256"],
        "ranker.npz": selection["ranker_sha256"],
    }
    for file, expected in files.items():
        if sha256(path / file) != expected:
            raise ValueError(f"Checkpoint mismatch: {file}")
    index, ids = ItemIndex.load(
        path / "item-stats.npz", sparse.load_npz(path / "refreshed-knn.npz")
    )
    return index, ids, TreeScores.load(path / "ranker.npz")


def profile(index, ids, tracks, ages):
    positions = {track: i for i, track in enumerate(ids)}
    if not tracks or len(ages) != len(tracks) or any(age < 0 for age in ages):
        raise ValueError("Supply one nonnegative age in days per listen")
    if any(t not in positions for t in tracks):
        raise ValueError("Unknown Music4All track ID")
    counts = Counter(positions[track] for track in tracks)
    columns = sorted(counts)
    dates = {}
    for track, age in zip(tracks, ages):
        i = positions[track]
        dates[i] = max(dates.get(i, 0), index.cutoff - age * DAY - 1)
    times = np.array([dates[i] for i in columns])
    row = sparse.csr_matrix(
        ([counts[i] for i in columns], ([0] * len(columns), columns)),
        shape=(1, len(ids)),
        dtype=np.float32,
    )
    return row, times


def recommend(bundle, tracks, ages, limit=10, catalog=None):
    index, ids, model = bundle
    row, times = profile(index, ids, tracks, ages)
    columns = row.indices
    scores, choices, features = index.shortlist(row, times, columns)
    predicted = np.full(len(ids), -np.inf)
    if len(choices):
        predicted[choices] = model.predict(features)
    output = {"synthetic_history": tracks, "days_ago": ages, "candidates": len(choices)}
    for method, values in (("item_knn", scores["item_knn"]), ("rerank", predicted)):
        output[method] = []
        for i in top_items(values, index.all_items, columns, limit):
            result = {"track_id": ids[i], "score": float(values[i])}
            if catalog:
                result.update(
                    {name: catalog[ids[i]][name] for name in ("artist", "title")}
                )
            output[method].append(result)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", nargs="?", type=Path, default=Path("."))
    parser.add_argument(
        "--tracks", nargs="+", default=["WMPyZbE6EvI5f4wF", "aUK9S7VD2EMvvqXt"]
    )
    parser.add_argument("--days-ago", nargs="+", type=int)
    parser.add_argument("--metadata-root", type=Path)
    parser.add_argument(
        "--limit", type=int, choices=range(1, 101), default=10, metavar="1-100"
    )
    args = parser.parse_args()
    ages = args.days_ago or list(range(len(args.tracks), 0, -1))
    catalog = read_catalog(args.metadata_root) if args.metadata_root else None
    print(
        json.dumps(
            recommend(load_bundle(args.bundle), args.tracks, ages, args.limit, catalog),
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        )
    )
