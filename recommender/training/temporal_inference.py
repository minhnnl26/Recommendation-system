"""Score a synthetic session or reproduce validation and test from saved weights."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy import sparse
from threadpoolctl import threadpool_limits

from data_utils import sha256
from item_knn import top_items
from temporal_metrics import evaluate, evaluation_users
from temporal_models import TemporalModels, checked_file


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_neural(models, report_path, neural_path):
    """A previous NeuMF run is usable only with the same rows and warm item order."""
    import torch

    from neumf import NeuMF

    report, neural = read(report_path), read(neural_path)
    reference = report_path
    if sha256(reference) != neural["reference_report_sha256"]:
        reference = neural_path.with_name("final_benchmark.json")
    if sha256(reference) != neural["reference_report_sha256"]:
        raise ValueError("Wrong NeuMF reference report")
    original = read(reference)
    if (
        original["item_knn_artifact"]["prepared_files"]
        != report["item_knn_artifact"]["prepared_files"]
        or neural["test_split_sha256"] != report["inference"]["test_sha256"]
        or neural["warm_items"] != int(models.warm.sum())
        or neural["k"] != report["config"]["k"]
    ):
        raise ValueError("NeuMF was trained on a different dataset or split")
    path = checked_file(
        neural_path.parent,
        {
            "filename": neural_path.stem + "-neumf.pt",
            "sha256": neural["checkpoint_sha256"],
        },
    )
    torch.set_num_threads(4)
    net = NeuMF(report["data"]["training_users"], neural["warm_items"])
    net.load_state_dict(torch.load(path, map_location="cpu", weights_only=True))
    net.eval()
    return net.scorer(np.flatnonzero(models.warm), len(models.warm))


def score(models, neural, user, history):
    scores = models.score(user, history)
    if neural is not None:
        scores["neumf"] = neural(user)
    return scores


def demo(models, ids, neural, user, tracks, limit):
    index = {track: i for i, track in enumerate(ids)}
    if any(t not in index for t in tracks):
        raise ValueError("Unknown track ID")
    selected = np.array([index[t] for t in tracks], dtype=int)
    history = sparse.csr_matrix(
        (np.ones(len(tracks), dtype=np.float32), (np.zeros_like(selected), selected)),
        shape=(1, len(ids)),
    )
    history.data = np.log1p(history.data)
    result = {}
    for name, values in score(models, neural, user, history).items():
        top = top_items(values, np.ones(len(ids), dtype=bool), selected, limit)
        result[name] = [{"track_id": ids[i], "score": float(values[i])} for i in top]
    return {"user_row": user, "synthetic_history": tracks, "top": result}


def verify(models, neural, report, neural_report, prepared):
    """Verify split identities, then recompute all five metrics on both splits."""
    expected = dict(report["item_knn_artifact"]["prepared_files"])
    expected["test.npz"] = report["inference"]["test_sha256"]
    for name, digest in expected.items():
        checked_file(prepared, {"filename": name, "sha256": digest})
    train, validation, test = (
        sparse.load_npz(prepared / f"{name}.npz").tocsr()
        for name in ("train", "validation", "test")
    )
    if not np.array_equal(models.warm, train.getnnz(axis=0) > 0):
        raise ValueError("Warm item order differs from train")
    history = train.astype(np.float32, copy=True)
    history.data = np.log1p(history.data)
    config = report["config"]
    results = {}
    for split, truth, seen in (
        ("validation", validation, train),
        ("test", test, (train + validation).tocsr()),
    ):
        _, users = evaluation_users(truth, config["seed"], config["eval_users"])
        reference = report[split]["all"]
        if len(users) != reference["evaluated_users"]:
            raise ValueError("Different evaluation cohort")
        metrics, _ = evaluate(
            truth,
            users,
            lambda u: score(models, neural, u, history[u]),
            np.ones_like(models.warm),
            seen,
            config["k"],
        )
        wanted = dict(reference["methods"])
        if neural is not None:
            wanted["neumf"] = (
                next(
                    x
                    for x in neural_report["validation"]
                    if x["epoch"] == neural_report["best_epoch"]
                )
                if split == "validation"
                else neural_report["test"]["neumf"]
            )
        if set(wanted) != set(metrics):
            raise ValueError("Different methods in saved report")
        for method, row in metrics.items():
            for key, value in row.items():
                if not np.isclose(value, wanted[method][key], rtol=0, atol=1e-10):
                    raise ValueError(f"Metric mismatch: {split} {method} {key}")
        results[split] = {"users": len(users), "methods": metrics}
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", nargs="?", type=Path, default=Path("models.json"))
    parser.add_argument("--neumf", type=Path, help="Optional NeuMF benchmark JSON")
    parser.add_argument(
        "--verify", type=Path, help="Path to the original prepared directory"
    )
    parser.add_argument("--user", type=int, default=0, help="Zero-based embedding row")
    parser.add_argument(
        "--tracks", nargs="+", default=["WMPyZbE6EvI5f4wF", "aUK9S7VD2EMvvqXt"]
    )
    parser.add_argument(
        "--limit", type=int, choices=range(1, 101), default=10, metavar="1-100"
    )
    args = parser.parse_args()
    with threadpool_limits(limits=1, user_api="blas"):
        models, ids = TemporalModels.load(args.report)
        neural = load_neural(models, args.report, args.neumf) if args.neumf else None
        if args.verify:
            result = verify(
                models,
                neural,
                read(args.report),
                read(args.neumf) if args.neumf else None,
                args.verify,
            )
        else:
            result = demo(models, ids, neural, args.user, args.tracks, args.limit)
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
