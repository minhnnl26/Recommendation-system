"""Test a fixed ranking decision on the original and reserved cohorts."""

import lightgbm as lgb
import numpy as np
from scipy import sparse
from threadpoolctl import threadpool_limits

from benchmark_rerank import read
from data_utils import sha256, write_json
from hybrid_candidates import COLUMNS, make_batch
from hybrid_metrics import control_scores, measure
from prepare_hybrid import arguments, context
from temporal_context import seconds
from temporal_metrics import evaluation_users, paired_interval
from temporal_models import Factors
from temporal_ranking import Snapshot
from train import fit_als


def locked(output):
    spec = read(output / "batches.json")
    choice = read(output / "selection.json")
    winner = max(
        choice["validation"], key=lambda key: choice["validation"][key]["ndcg"]
    )
    if (
        choice["selected"] != winner
        or sha256(output / "batches.json") != choice["batches_sha256"]
        or tuple(spec["columns"]) != COLUMNS
    ):
        raise ValueError("Inconsistent model selection")
    models = {}
    for obj, info in choice["models"].items():
        path = output / f"{obj}.txt"
        if sha256(path) != info["sha256"]:
            raise ValueError("Changed model")
        model = lgb.Booster(model_file=str(path))
        if (
            tuple(model.feature_name()) != COLUMNS
            or model.current_iteration() != info["rounds"]
        ):
            raise ValueError("Incompatible model")
        models[f"{obj}_{info['rounds']}"] = model
    return spec, choice, models


def score_batch(batch, stage, n, k, previous, prior, models):
    methods, ndcg = {}, {}

    def add(name, s, mask=15):
        methods[name], ndcg[name] = measure(batch, s, n, k, mask)
        r = methods[name]
        print(stage, name, r["ndcg"], r["precision"], r["hit_users"])

    add("item_knn", batch.features[:, 0], 1)
    add("control", control_scores(batch, previous / "ranker.npz"))
    if stage == "primary":
        np.testing.assert_allclose(
            methods["control"]["ndcg"],
            prior["refreshed"]["methods"]["rerank"]["ndcg"],
            atol=1e-12,
        )
    for name, model in models.items():
        add(name, model.predict(batch.features, num_threads=4))
    return methods, ndcg


def evaluate(base, previous, metadata, output):
    spec, choice, models = locked(output)
    report, events, shape, codes, genre, files = context(base, previous, metadata)
    if (
        files != spec["files"]
        or files["genre"] != report["cold_content_artifact"]["genre_sha256"]
    ):
        raise ValueError("Different training snapshot")
    cfg = report["config"]
    cutoff = seconds(report["data"]["split"]["test_start"])
    refit = output / "refit"
    saved = read(refit / "manifest.json")
    prior = read(previous / "test_results.json")
    manifest = read(output / "external" / "cohort.json")
    if (
        saved["past_sha256"] != files["past"]
        or sha256(refit / "als.npz") != saved["files"]["als.npz"]
        or sha256(previous / "refreshed-knn.npz") != prior["refreshed_knn_sha256"]
    ):
        raise ValueError("Refreshed retrieval mismatch")
    if (
        manifest["reference_sha256"] != files["reference"]
        or manifest["cutoff"] != cutoff
        or manifest["users"] != shape[0]
        or manifest["skipped_after_excluding_original"] != shape[0]
    ):
        raise ValueError("Wrong external cohort")
    results = {
        "selection_sha256": sha256(output / "selection.json"),
        "selected": choice["selected"],
        "k": cfg["k"],
        "cutoff": cutoff,
        "refit_sha256": sha256(refit / "manifest.json"),
        "cohort_sha256": sha256(output / "external" / "cohort.json"),
    }
    for stage in ("primary", "external"):
        primary = stage == "primary"
        if primary:
            sim = sparse.load_npz(previous / "refreshed-knn.npz")
            target = base / "prepared" / "test.npz"
            digest = prior["test_sha256"]
        else:
            sim = None
            path = output / "external" / "past.npz"
            if sha256(path) != manifest["past_sha256"]:
                raise ValueError("Wrong past file")
            with np.load(path, allow_pickle=False) as arrays:
                events = dict(arrays)
            target = output / "external" / "target.npz"
            digest = manifest["target_sha256"]
        if sha256(target) != digest or events["time"].max() >= cutoff:
            raise ValueError("Wrong test labels or future event in features")
        snap = Snapshot.build(events, shape, cutoff, codes, sim)
        truth = sparse.load_npz(target).tocsr()
        _, users = evaluation_users(truth, cfg["seed"], cfg["eval_users"])
        als = (
            Factors.read(refit / "als.npz", *shape)
            if primary
            else fit_als(snap.history, cfg)
        )
        batch = make_batch(snap, als, genre, truth, users)
        methods, ndcg = score_batch(
            batch, stage, shape[1], cfg["k"], previous, prior, models
        )
        results[stage] = {
            "users": len(users),
            "total_truth": int(batch.truth.sum()),
            "cold_truth": int(batch.cold.sum()),
            "history_events": len(events["time"]),
            "history_pairs": snap.history.nnz,
            "test_sha256": digest,
            "methods": methods,
            "delta_vs_control": paired_interval(
                ndcg, choice["challenger"], "control", cfg["seed"]
            ),
            "delta_vs_item_knn": paired_interval(
                ndcg, choice["selected"], "item_knn", cfg["seed"]
            ),
            "exploratory_lambdarank_vs_binary": paired_interval(
                ndcg,
                f"lambdarank_{choice['models']['lambdarank']['rounds']}",
                f"binary_{choice['models']['binary']['rounds']}",
                cfg["seed"],
            ),
        }
        del batch, snap, als
    write_json(output / "results.json", results)


if __name__ == "__main__":
    with threadpool_limits(limits=1, user_api="blas"):
        evaluate(**vars(arguments(__doc__)))
