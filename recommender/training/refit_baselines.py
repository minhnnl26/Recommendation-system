"""Refit fixed ALS/BPR/NeuMF configurations on events strictly before test."""

import argparse
from pathlib import Path

import numpy as np
from scipy import sparse
from threadpoolctl import threadpool_limits

from benchmark_rerank import load_context, read
from benchmark_temporal import fit_bpr
from data_utils import sha256, write_json
from temporal_context import counts, seconds
from temporal_metrics import evaluate, evaluation_users
from temporal_models import Factors
from train import fit_als


def fit(train, cfg, epochs, out):
    import torch

    from benchmark_neumf import neural_epochs

    torch.set_num_threads(cfg["threads"])
    torch.set_num_interop_threads(1)
    warm = train.getnnz(axis=0) > 0
    out.mkdir(parents=True, exist_ok=True)
    np.save(out / "warm.npy", np.flatnonzero(warm))
    print("Refitting on", train.shape, train.nnz, "pairs", int(train.sum()), "events")
    fit_als(train, cfg).save(str(out / "als.npz"))
    fit_bpr(train.sign(), warm, cfg["seed"]).save(str(out / "bpr.npz"))
    print("Saved ALS and BPR")
    for _, net, indices, _ in neural_epochs(train, cfg["seed"], epochs):
        pass
    np.testing.assert_array_equal(indices, np.flatnonzero(warm))
    torch.save(net.state_dict(), out / "neumf.pt")


def scorers(out, shape):
    import torch

    from neumf import NeuMF

    warm = np.load(out / "warm.npy", allow_pickle=False)
    users, n = shape
    als = Factors.read(out / "als.npz", users, n)
    bpr = Factors.read(out / "bpr.npz", users, len(warm))
    net = NeuMF(users, len(warm))
    net.load_state_dict(
        torch.load(out / "neumf.pt", map_location="cpu", weights_only=True)
    )
    net.eval()
    neural = net.scorer(warm, n)

    def score(u):
        a, b = np.full(n, -np.inf), np.full(n, -np.inf)
        a[warm] = np.maximum(als.item_factors @ als.user_factors[u], 0)[warm]
        b[warm] = bpr.item_factors @ bpr.user_factors[u]
        return {"als": a, "bpr": b, "neumf": neural(u)}

    return score


def run(args):
    reference = args.base / "final_benchmark.json"
    config, events, shape, _ = load_context(
        reference, args.previous, args.metadata / "id_information.csv"
    )
    cfg = config["config"]
    prior = read(args.base / "neumf_benchmark.json")
    if sha256(reference) != prior["reference_report_sha256"]:
        raise ValueError("Incorrect NeuMF selection")
    epochs = max(prior["validation"], key=lambda x: x["ndcg"])["epoch"]
    if epochs != prior["best_epoch"]:
        raise ValueError("NeuMF epoch mismatch")
    cutoff = seconds(config["data"]["split"]["test_start"])
    train = counts(events, shape, cutoff)
    out = args.output / "refit"
    if args.mode == "fit":
        fit(train, cfg, epochs, out)
        write_json(
            out / "manifest.json",
            {
                "epochs": epochs,
                "seed": cfg["seed"],
                "users": shape[0],
                "catalog": shape[1],
                "past_sha256": sha256(args.previous / "past.npz"),
                "mapping": config["item_knn_artifact"]["prepared_files"][
                    "item_ids.json"
                ],
                "files": {
                    f: sha256(out / f)
                    for f in ("warm.npy", "als.npz", "bpr.npz", "neumf.pt")
                },
            },
        )
        return
    import torch

    torch.set_num_threads(cfg["threads"])
    manifest = read(out / "manifest.json")
    if any(
        sha256(out / name) != digest for name, digest in manifest["files"].items()
    ) or manifest["past_sha256"] != sha256(args.previous / "past.npz"):
        raise ValueError("Refit checkpoint mismatch")
    np.testing.assert_array_equal(
        np.load(out / "warm.npy"), np.flatnonzero(train.getnnz(axis=0))
    )
    target = args.base / "prepared" / "test.npz"
    if sha256(target) != prior["test_split_sha256"]:
        raise ValueError("Test split mismatch")
    truth = sparse.load_npz(target).tocsr()
    if truth.multiply(train).nnz:
        raise ValueError("Target in train")
    _, users = evaluation_users(truth, cfg["seed"], cfg["eval_users"])
    metrics, ndcg = evaluate(
        truth, users, scorers(out, shape), np.ones(shape[1], bool), train, cfg["k"]
    )
    for name, row in metrics.items():
        row["hits"] = round(row["precision"] * len(users) * cfg["k"])
        row["hit_users"] = int(np.count_nonzero(ndcg[name]))
        row["hit_rate"] = row["hit_users"] / len(users)
    result = {
        "users": len(users),
        "events": int(train.sum()),
        "pairs": train.nnz,
        "test_sha256": sha256(target),
        "methods": metrics,
    }
    print(result)
    write_json(out / "results.json", result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["fit", "test"])
    for name in ("base", "previous", "metadata", "output"):
        parser.add_argument(name, type=Path)
    with threadpool_limits(limits=1, user_api="blas"):
        run(parser.parse_args())
