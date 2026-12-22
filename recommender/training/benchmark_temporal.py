"""Compare recommenders on an identical temporal split and cold-item candidates."""

import argparse
import json
import time
from pathlib import Path

import numpy as np
from implicit.cpu.bpr import BayesianPersonalizedRanking
from implicit.nearest_neighbours import CosineRecommender
from scipy import sparse
from threadpoolctl import threadpool_limits

from compare_content import load_tags
from data_utils import sha256, write_json
from item_knn import (
    COLD_TAG_WEIGHTS,
    cold_content_scores,
    content_scores,
    item_knn_scores,
    top_items,
)
from temporal_metrics import evaluate, evaluation_users, paired_interval
from temporal_models import Factors, TemporalModels, save_components
from train import fit_als


def fit_bpr(pairs, warm, seed):
    bpr = BayesianPersonalizedRanking(
        factors=64,
        learning_rate=0.05,
        regularization=0.01,
        iterations=50,
        verify_negative_samples=True,
        num_threads=1,
        random_state=seed,
    )
    bpr.fit(pairs[:, warm].tocsr(), show_progress=False)
    return bpr


def run(run_path, tags_path, output):
    config = json.loads((run_path / "config.json").read_text())
    prepared = run_path / "prepared"
    manifest = json.loads((prepared / "manifest.json").read_text())
    if manifest["split"]["kind"] != "global_temporal":
        raise ValueError("Expected a temporal split")
    train = sparse.load_npz(prepared / "train.npz").astype(np.float32)
    validation = sparse.load_npz(prepared / "validation.npz")
    genre = sparse.load_npz(prepared / "genre.npz")
    item_ids = json.loads((prepared / "item_ids.json").read_text())
    tags = load_tags(tags_path, item_ids)
    seed, k = config["seed"], config["k"]
    popularity = np.log1p(np.asarray(train.sum(axis=0)).ravel())
    popularity /= popularity.max()
    warm = popularity > 0
    history = train.copy()
    history.data = np.log1p(history.data)
    pairs = train.copy()
    pairs.data.fill(1)

    started = time.monotonic()
    als = fit_als(train, config)
    als_seconds = time.monotonic() - started
    started = time.monotonic()
    knn = CosineRecommender(K=101, num_threads=config["threads"])
    knn.fit(pairs, show_progress=False)
    knn_seconds = time.monotonic() - started
    started = time.monotonic()
    bpr = fit_bpr(pairs, warm, seed)
    bpr_seconds = time.monotonic() - started
    print("Finished fitting ALS, Item-kNN and BPR", flush=True)

    output.parent.mkdir(parents=True, exist_ok=True)
    weights = config["hybrid_weights"]
    inference = save_components(output, prepared, als, bpr, popularity, weights)
    models = TemporalModels(
        Factors(als.user_factors, als.item_factors),
        Factors(bpr.user_factors, bpr.item_factors),
        knn.similarity,
        genre,
        tags,
        popularity,
        warm,
        weights,
    )

    def score_user(user):
        return models.score(user, history[user])

    def score_cold(user):
        genre_score = content_scores(history[user], genre)
        tag_score = content_scores(history[user], tags)
        return {
            "random": np.random.default_rng([seed, int(user)]).random(train.shape[1]),
            **cold_content_scores(genre_score, tag_score, ~warm),
        }

    def measure(truth, seen, comparisons=(), chosen_cold=None):
        cold = truth.multiply(~warm).tocsr()
        cold.eliminate_zeros()

        eligible, users = evaluation_users(truth, seed, config["eval_users"])
        eligible_cold, cold_users = evaluation_users(cold, seed, config["eval_users"])
        methods, ndcg = evaluate(truth, users, score_user, np.ones_like(warm), seen, k)
        cold_methods, cold_ndcg = evaluate(cold, cold_users, score_cold, ~warm, seen, k)
        return {
            "all": {
                "eligible_users": eligible,
                "evaluated_users": len(users),
                "relevant_pairs": truth.nnz,
                "methods": methods,
                "paired_ndcg": {
                    f"{left}_minus_{right}": paired_interval(ndcg, left, right, seed)
                    for left, right in comparisons
                    if left != right
                },
            },
            "cold": {
                "eligible_users": eligible_cold,
                "evaluated_users": len(cold_users),
                "relevant_pairs": cold.nnz,
                "methods": cold_methods,
                "tags_minus_genre_ndcg": paired_interval(
                    cold_ndcg, "content_tags", "content_genre", seed
                ),
                "paired_ndcg": {
                    f"{chosen_cold}_minus_{reference}": paired_interval(
                        cold_ndcg, chosen_cold, reference, seed
                    )
                    for reference in ("random", "content_genre", "content_tags")
                    if chosen_cold and chosen_cold != reference
                },
            },
        }

    val = measure(validation, train)
    chosen = max(
        val["all"]["methods"], key=lambda method: val["all"]["methods"][method]["ndcg"]
    )
    chosen_cold = max(
        COLD_TAG_WEIGHTS, key=lambda method: val["cold"]["methods"][method]["ndcg"]
    )
    print(f"Chosen on validation by NDCG@{k}: {chosen}", flush=True)
    print(f"Cold-item method chosen on validation: {chosen_cold}", flush=True)
    test = sparse.load_npz(prepared / "test.npz")
    result = {
        "data": manifest,
        "inference": inference,
        "tags_sha256": sha256(tags_path),
        "config": config,
        "item_knn_retained_per_track_including_self": knn.K,
        "bpr": {
            "factors": 64,
            "learning_rate": 0.05,
            "regularization": 0.01,
            "iterations": 50,
            "threads": 1,
        },
        "training_seconds": {
            "als": als_seconds,
            "item_knn": knn_seconds,
            "bpr": bpr_seconds,
        },
        "cold_candidates": int((~warm).sum()),
        "chosen_by_validation_ndcg": chosen,
        "cold_chosen_by_validation_ndcg": chosen_cold,
        "validation": val,
        "test": measure(
            test,
            (train + validation).tocsr(),
            comparisons=[(chosen, "als"), (chosen, "item_knn"), (chosen, "popularity")],
            chosen_cold=chosen_cold,
        ),
    }
    knn_path = output.with_name(output.stem + "-item-knn.npz")
    sparse.save_npz(knn_path, knn.similarity)
    result["item_knn_artifact"] = {
        "filename": knn_path.name,
        "sha256": sha256(knn_path),
        "prepared_files": {
            name: sha256(prepared / name)
            for name in (
                "item_ids.json",
                "user_ids.json",
                "train.npz",
                "validation.npz",
            )
        },
    }
    tags_artifact = output.with_name(output.stem + "-tags.npz")
    sparse.save_npz(tags_artifact, tags)
    result["cold_content_artifact"] = {
        "filename": tags_artifact.name,
        "sha256": sha256(tags_artifact),
        "genre_sha256": sha256(prepared / "genre.npz"),
        "tags_weight": COLD_TAG_WEIGHTS[chosen_cold],
    }
    write_json(output, result)
    print(f"Wrote {output}", flush=True)


def demo_item_knn(run_path, report_path, user_id, limit):
    if not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")
    report = json.loads(report_path.read_text())
    artifact = report["item_knn_artifact"]
    model_file = report_path.with_name(artifact["filename"])
    prepared = run_path / "prepared"
    checks = {model_file: artifact["sha256"]}
    checks.update(
        {prepared / name: digest for name, digest in artifact["prepared_files"].items()}
    )
    for path, digest in checks.items():
        if sha256(path) != digest:
            raise ValueError(f"Artifact checksum mismatch: {path.name}")
    users = json.loads((prepared / "user_ids.json").read_text())
    items = json.loads((prepared / "item_ids.json").read_text())
    train = sparse.load_npz(prepared / "train.npz")
    validation = sparse.load_npz(prepared / "validation.npz")
    similarity = sparse.load_npz(model_file)
    user = users.index(user_id) if user_id else int(np.argmax(train.getnnz(axis=1)))
    history = train[user].copy()
    history.data = np.log1p(history.data)
    scores = item_knn_scores(history, similarity)
    excluded = np.union1d(history.indices, validation[user].indices)
    top = top_items(scores, np.ones(len(items), dtype=bool), excluded, limit)
    return {
        "algorithm": "item_knn",
        "model_sha256": artifact["sha256"],
        "user_id": users[user],
        "history_items": history.nnz,
        "recommendations": [
            {"track_id": items[item], "score": float(scores[item])} for item in top
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("output", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--tags", type=Path, help="fit and evaluate on this tags dictionary"
    )
    mode.add_argument(
        "--demo-user",
        nargs="?",
        const="",
        help="run inference from an existing benchmark",
    )
    parser.add_argument("--limit", type=int, default=10)
    args = parser.parse_args()
    with threadpool_limits(limits=1, user_api="blas"):
        if args.demo_user is None:
            run(args.run, args.tags, args.output)
        else:
            print(
                json.dumps(
                    demo_item_knn(args.run, args.output, args.demo_user, args.limit),
                    indent=2,
                )
            )
