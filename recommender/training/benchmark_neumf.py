"""Evaluate a NeuMF variant against the existing temporal benchmark."""

import argparse
import copy
import json
import time
from pathlib import Path

import numpy as np
import torch
from scipy import sparse
from torch.nn import functional as F

from data_utils import sha256, write_json
from item_knn import item_knn_scores
from neumf import NeuMF
from temporal_metrics import evaluate, evaluation_users, paired_interval


def unseen_negatives(users, train_pairs, item_count, rng):
    negatives = rng.integers(item_count, size=users.size)
    while True:
        proposed = users * item_count + negatives
        found = np.searchsorted(train_pairs, proposed)
        matched = train_pairs[np.minimum(found, train_pairs.size - 1)] == proposed
        if not matched.any():
            return negatives
        negatives[matched] = rng.integers(item_count, size=matched.sum())


def neural_epochs(train, seed, epochs, batch_size=8192):
    """Yield live weights after each CPU epoch for selection or a fixed refit."""
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    warm_indices = np.flatnonzero(train.getnnz(axis=0))
    warm_train = train[:, warm_indices].tocsr()
    warm_train.sort_indices()
    item_count = warm_indices.size
    counts = warm_train.getnnz(axis=1)
    if not item_count or np.any(counts >= item_count):
        raise ValueError("Every training user must have an unobserved warm candidate")
    users = np.repeat(np.arange(train.shape[0]), counts)
    items = warm_train.indices.astype(np.int64)
    train_pairs = users * item_count + items
    model = NeuMF(train.shape[0], item_count)
    embedding_params = [
        model.user_gmf.weight,
        model.item_gmf.weight,
        model.user_mlp.weight,
        model.item_mlp.weight,
    ]
    dense_params = list(model.layers.parameters()) + list(model.output.parameters())
    embedding_optimizer = torch.optim.Adagrad(embedding_params, lr=0.05)
    dense_optimizer = torch.optim.Adam(dense_params, lr=0.002, weight_decay=1e-5)
    training_seconds = 0.0

    for epoch in range(1, epochs + 1):
        model.train()
        started = time.monotonic()
        indices = rng.permutation(users.size)
        total_loss = 0.0
        for start in range(0, users.size, batch_size):
            batch = indices[start : start + batch_size]
            batch_users = users[batch]
            negatives = unseen_negatives(batch_users, train_pairs, item_count, rng)
            u = torch.from_numpy(batch_users)
            pos = torch.from_numpy(items[batch])
            neg = torch.from_numpy(negatives)
            embedding_optimizer.zero_grad(set_to_none=True)
            dense_optimizer.zero_grad(set_to_none=True)
            loss = (F.softplus(-model(u, pos)) + F.softplus(model(u, neg))).mean() / 2
            loss.backward()
            embedding_optimizer.step()
            dense_optimizer.step()
            total_loss += loss.item() * batch.size
        training_seconds += time.monotonic() - started
        print(
            f"Epoch {epoch}/{epochs} · loss {total_loss / users.size:.5f}", flush=True
        )
        yield epoch, model, warm_indices, training_seconds


def benchmark(report_path, output, epochs, threads):
    if output.resolve() == report_path.resolve():
        raise ValueError("Use a separate NeuMF output path")
    torch.set_num_threads(threads)
    torch.set_num_interop_threads(1)
    source = json.loads(report_path.read_text())
    reference = source["item_knn_artifact"]
    prepared = report_path.parent / "prepared"
    similarity_path = report_path.with_name(reference["filename"])
    checks = {
        prepared / name: digest for name, digest in reference["prepared_files"].items()
    }
    checks[similarity_path] = reference["sha256"]
    for path, expected in checks.items():
        if sha256(path) != expected:
            raise ValueError(f"Artifact checksum mismatch: {path.name}")

    config = source["config"]
    seed, k = config["seed"], config["k"]
    train = sparse.load_npz(prepared / "train.npz").tocsr()
    validation = sparse.load_npz(prepared / "validation.npz").tocsr()
    similarity = sparse.load_npz(similarity_path).tocsr()
    weighted = train.copy()
    weighted.data = np.log1p(weighted.data)
    candidates = np.ones(train.shape[1], dtype=bool)
    _, val_users = evaluation_users(validation, seed, config["eval_users"])
    batch_size = 8192
    best_ndcg = -np.inf
    best_state = None
    val_log = []
    for epoch, model, warm_indices, training_seconds in neural_epochs(
        train, seed, epochs, batch_size
    ):
        if epoch % 3 and epoch != epochs:
            continue
        model.eval()
        score = model.scorer(warm_indices, train.shape[1])
        metrics, _ = evaluate(
            validation,
            val_users,
            lambda user, score=score: {"neumf": score(user)},
            candidates,
            train,
            k,
        )
        val_log.append({"epoch": epoch, **metrics["neumf"]})
        ndcg = metrics["neumf"]["ndcg"]
        print(f"Validation NDCG@{k}: {ndcg:.6f}", flush=True)
        if ndcg > best_ndcg:
            best_ndcg = ndcg
            best_state = copy.deepcopy(model.state_dict())
            best_epoch = epoch

    item_count = warm_indices.size
    model.load_state_dict(best_state)
    model.eval()
    neural_score = model.scorer(warm_indices, train.shape[1])
    test_path = prepared / "test.npz"
    test = sparse.load_npz(test_path).tocsr()
    _, test_users = evaluation_users(test, seed, config["eval_users"])
    metrics, user_ndcg = evaluate(
        test,
        test_users,
        lambda user: {
            "neumf": neural_score(user),
            "item_knn": item_knn_scores(weighted[user], similarity),
        },
        candidates,
        (train + validation).tocsr(),
        k,
    )
    if len(test_users) != source["test"]["all"]["evaluated_users"] or not np.isclose(
        metrics["item_knn"]["ndcg"],
        source["test"]["all"]["methods"]["item_knn"]["ndcg"],
    ):
        raise ValueError("The Item-kNN reference did not reproduce on this test split")

    output.parent.mkdir(parents=True, exist_ok=True)
    checkpoint = output.with_name(output.stem + "-neumf.pt")
    torch.save(best_state, checkpoint)
    write_json(
        output,
        {
            "architecture": "NeuMF, GMF + MLP 32/16/8, 16 dimensions per branch",
            "objective": "Pointwise binary cross-entropy, one uniformly sampled unobserved warm item per positive",
            "seed": seed,
            "k": k,
            "device": "cpu",
            "threads": threads,
            "torch": torch.__version__,
            "max_epochs": epochs,
            "best_epoch": best_epoch,
            "batch_size": batch_size,
            "warm_items": int(item_count),
            "embedding_optimizer": "Adagrad, lr=0.05",
            "dense_optimizer": "Adam, lr=0.002, weight_decay=1e-5",
            "fit_seconds": training_seconds,
            "reference_report_sha256": sha256(report_path),
            "test_split_sha256": sha256(test_path),
            "checkpoint_sha256": sha256(checkpoint),
            "validation_users": len(val_users),
            "validation": val_log,
            "test_users": len(test_users),
            "test": metrics,
            "neumf_minus_item_knn_ndcg": paired_interval(
                user_ndcg, "neumf", "item_knn", seed
            ),
        },
    )
    print(f"Wrote {output}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference_report", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--epochs", type=int, default=12, choices=range(1, 101), metavar="1–100"
    )
    parser.add_argument(
        "--threads", type=int, default=4, choices=range(1, 65), metavar="1–64"
    )
    args = parser.parse_args()
    benchmark(args.reference_report, args.output, args.epochs, args.threads)
