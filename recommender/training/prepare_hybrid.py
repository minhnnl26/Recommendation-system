"""Prepare historical training folds and validation only, never test labels."""

import argparse
from itertools import pairwise
from pathlib import Path

import numpy as np
from scipy import sparse
from threadpoolctl import threadpool_limits

from benchmark_rerank import FOLDS, load_context, read
from data_utils import sha256, write_json
from hybrid_candidates import COLUMNS, make_batch
from temporal_context import counts, new_pairs, seconds
from temporal_metrics import evaluation_users
from temporal_ranking import Snapshot
from train import fit_als


def context(base, previous, metadata):
    reference = base / "final_benchmark.json"
    info = metadata / "id_information.csv"
    selection = read(previous / "selection.json")
    genre = base / "prepared" / "genre.npz"
    files = {
        "reference": sha256(reference),
        "metadata": sha256(info),
        "ranker": sha256(previous / "ranker.npz"),
        "genre": sha256(genre),
        "past": sha256(previous / "past.npz"),
    }
    if any(
        files[k] != selection[v + "_sha256"]
        for k, v in (
            ("reference", "report"),
            ("metadata", "metadata"),
            ("ranker", "ranker"),
        )
    ):
        raise ValueError("Control data or model mismatch")
    return (
        *load_context(reference, previous, info),
        sparse.load_npz(genre).tocsr(),
        files,
    )


def prepare(base, previous, metadata, output):
    report, events, shape, codes, genre, files = context(base, previous, metadata)
    cfg = report["config"]
    split = report["data"]["split"]
    valid = seconds(split["validation_start"])
    boundaries = [seconds(t) for t in FOLDS] + [valid, seconds(split["test_start"])]
    if boundaries != sorted(set(boundaries)):
        raise ValueError("Invalid dates")
    stats = {}
    output.mkdir(exist_ok=True, parents=True)
    for idx, (start, end) in enumerate(pairwise(boundaries)):
        is_val = start == valid
        name = "validation" if is_val else f"fold{idx}"
        sim = (
            sparse.load_npz(base / report["item_knn_artifact"]["filename"])
            if is_val
            else None
        )
        snap = Snapshot.build(events, shape, start, codes, sim)
        x = snap.history
        target = new_pairs(x, counts(events, shape, end))
        if is_val:
            _, users = evaluation_users(target, cfg["seed"], cfg["eval_users"])
        else:
            users = np.flatnonzero((x.getnnz(axis=1) > 0) & (target.getnnz(axis=1) > 0))
        print(name, len(users), "profiles")
        batch = make_batch(snap, fit_als(x, cfg), genre, target, users)
        path = output / (name + ".npz")
        batch.save(path)
        stats[name] = {
            "start": start,
            "end": end,
            "users": len(users),
            "candidates": len(batch.items),
            "positive": int(batch.labels.sum()),
            "sha256": sha256(path),
        }
        print(name, stats[name])
        del batch, snap
    write_json(
        output / "batches.json",
        {
            "files": files,
            "columns": COLUMNS,
            "batches": stats,
            "catalog": shape[1],
            "seed": cfg["seed"],
            "k": cfg["k"],
        },
    )


def arguments(description):
    parser = argparse.ArgumentParser(description=description)
    for key in ("base", "previous", "metadata", "output"):
        parser.add_argument(key, type=Path)
    return parser.parse_args()


if __name__ == "__main__":
    with threadpool_limits(limits=1, user_api="blas"):
        prepare(**vars(arguments(__doc__)))
