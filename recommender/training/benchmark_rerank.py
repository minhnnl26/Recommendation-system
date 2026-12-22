"""Select an Item-kNN reranker on validation, then test frozen and refreshed histories."""

import argparse
import itertools
import json
from pathlib import Path

import numpy as np
from scipy import sparse
from sklearn.ensemble import HistGradientBoostingClassifier
from threadpoolctl import threadpool_limits

from data_utils import read_catalog, sha256, write_json
from rerank_demo import load_bundle
from temporal_context import check_context, counts, new_pairs, seconds
from temporal_metrics import evaluate, evaluation_users, paired_interval
from temporal_ranking import FEATURES, Snapshot, TreeScores, artist_codes

FOLDS = ("2014-03-10 07:37:21+00:00", "2015-09-10 07:37:21+00:00")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_context(reference, work, metadata):
    config = read(reference)
    manifest = read(work / "past.json")
    if manifest["report_sha256"] != sha256(reference) or manifest[
        "past_sha256"
    ] != sha256(work / "past.npz"):
        raise ValueError("Different split or event time file")
    prepared = reference.parent / "prepared"
    knn = config["item_knn_artifact"]
    for name, digest in knn["prepared_files"].items():
        if sha256(prepared / name) != digest:
            raise ValueError("Wrong reference file: " + name)
    if sha256(reference.parent / knn["filename"]) != knn["sha256"]:
        raise ValueError("Wrong similarity matrix")
    with np.load(work / "past.npz", allow_pickle=False) as archive:
        events = dict(archive)
    check_context(events, prepared, config["data"]["split"])
    ids = read(prepared / "item_ids.json")
    codes = artist_codes(ids, read_catalog(metadata.parent))
    shape = (config["data"]["training_users"], len(ids))
    return config, events, shape, codes


def training_pairs(events, shape, codes, train_end):
    # Each row is scored from information strictly before its fold boundary.
    # Keep negative examples from the actual shortlist, without injecting positives.
    boundaries = [seconds(date) for date in FOLDS] + [train_end]
    if sorted(set(boundaries)) != boundaries:
        raise ValueError("Training snapshots must end before validation")
    rows, labels, summary = [], [], []
    for start, end in itertools.pairwise(boundaries):
        snapshot = Snapshot.build(events, shape, start, codes)
        x = snapshot.history
        target = new_pairs(x, counts(events, shape, end))
        users = np.flatnonzero((x.getnnz(axis=1) > 0) & (target.getnnz(axis=1) > 0))
        n, positives = 0, 0
        for user in users:
            _, items, features = snapshot.candidates(user, x[user].indices)
            if not len(items):
                continue
            hits = np.isin(items, target[user].indices, assume_unique=True)
            rows.append(features)
            labels.append(hits)
            n += len(items)
            positives += int(hits.sum())
        summary.append(
            {
                "start": start,
                "end": end,
                "users": len(users),
                "candidates": n,
                "hits": positives,
            }
        )
        print("Internal split", summary[-1], flush=True)
    return np.vstack(rows), np.concatenate(labels), summary


def fit_ranker(events, shape, codes, train_end, seed, path):
    features, y, folds = training_pairs(events, shape, codes, train_end)
    model = HistGradientBoostingClassifier(
        max_iter=80,
        max_leaf_nodes=15,
        max_depth=4,
        learning_rate=0.08,
        min_samples_leaf=120,
        l2_regularization=2,
        early_stopping=False,
        random_state=seed,
    )
    model.fit(features, y)
    TreeScores.from_estimator(model).save(path)
    ranker = TreeScores.load(path)
    sample = features[:: max(1, len(features) // 2048)]
    np.testing.assert_allclose(
        ranker.predict(sample), model.decision_function(sample), atol=1e-10
    )
    return ranker, folds


def score_user(snapshot, ranker, user, excluded):
    scores, items, features = snapshot.candidates(user, excluded)
    trees = np.full(len(snapshot.index.all_items), -np.inf)
    if len(items):
        trees[items] = ranker.predict(features)
    scores["rerank"] = trees
    # Reciprocal-rank fusion prevents either source's units from dominating.
    blend = np.full(len(trees), -np.inf)
    blend[items] = 0
    for values in (scores["item_knn"], trees):
        order = items[np.lexsort((items, -values[items]))]
        blend[order] += 1 / (10 + np.arange(1, len(items) + 1))
    scores["blend"] = blend
    return scores


def measure(snapshot, ranker, target, seen, cfg, selected=None):
    _, users = evaluation_users(target, cfg["seed"], cfg["eval_users"])

    def score(u):
        scores = score_user(snapshot, ranker, u, seen[u].indices)
        if selected is None:
            return scores
        return {key: scores[key] for key in dict.fromkeys(("item_knn", selected))}

    results, ndcg = evaluate(
        target, users, score, snapshot.index.all_items, seen, cfg["k"]
    )
    for name, row in results.items():
        row["hit_users"] = int(np.count_nonzero(ndcg[name]))
        row["hit_rate"] = row["hit_users"] / len(users)
        row["hits"] = round(row["precision"] * len(users) * cfg["k"])
    best = selected or max(results, key=lambda key: results[key]["ndcg"])
    return {
        "users": len(users),
        "methods": results,
        "selected": best,
        "delta_ndcg_vs_item_knn": paired_interval(ndcg, best, "item_knn", cfg["seed"]),
    }


def check_reference(measured, reference):
    if measured["users"] != reference["evaluated_users"]:
        raise ValueError("Wrong evaluation cohort")
    for key, value in reference["methods"]["item_knn"].items():
        if not np.isclose(
            measured["methods"]["item_knn"][key], value, rtol=0, atol=1e-10
        ):
            raise ValueError(f"Item-kNN reference mismatch: {key}")


def select(reference, work, metadata, config, events, shape, codes, ranker, folds):
    cfg = config["config"]
    split = config["data"]["split"]
    sim = sparse.load_npz(reference.with_name(config["item_knn_artifact"]["filename"]))
    snapshot = Snapshot.build(
        events, shape, seconds(split["validation_start"]), codes, sim
    )
    validation = sparse.load_npz(
        reference.parent / "prepared" / "validation.npz"
    ).tocsr()
    result = measure(snapshot, ranker, validation, snapshot.history, cfg)
    check_reference(result, config["validation"]["all"])
    selection = {
        "report_sha256": sha256(reference),
        "metadata_sha256": sha256(metadata),
        "past_sha256": sha256(work / "past.npz"),
        "ranker_sha256": sha256(work / "ranker.npz"),
        "feature_names": FEATURES,
        "folds": folds,
        "validation": result,
    }
    write_json(work / "selection.json", selection)
    print(json.dumps(result, indent=2))


def test_selected(reference, work, metadata, config, events, shape, codes):
    selection = read(work / "selection.json")
    for name, path in (
        ("report", reference),
        ("metadata", metadata),
        ("past", work / "past.npz"),
        ("ranker", work / "ranker.npz"),
    ):
        if sha256(path) != selection[f"{name}_sha256"]:
            raise ValueError("Different validation input: " + name)
    selected = selection["validation"]["selected"]
    if selected != max(
        selection["validation"]["methods"],
        key=lambda m: selection["validation"]["methods"][m]["ndcg"],
    ):
        raise ValueError("Selection is not the validation winner")
    ranker = TreeScores.load(work / "ranker.npz")
    prepared = reference.parent / "prepared"
    cfg, split = config["config"], config["data"]["split"]
    test = sparse.load_npz(prepared / "test.npz").tocsr()
    seen = (
        sparse.load_npz(prepared / "train.npz")
        + sparse.load_npz(prepared / "validation.npz")
    ).tocsr()
    if test.multiply(seen).nnz:
        raise ValueError("Seen track in the target")
    results = {
        "selection_sha256": sha256(work / "selection.json"),
        "test_sha256": sha256(prepared / "test.npz"),
        "k": cfg["k"],
        "method": selected,
    }
    for protocol, cutoff in (
        ("frozen", split["validation_start"]),
        ("refreshed", split["test_start"]),
    ):
        sim = (
            sparse.load_npz(
                reference.with_name(config["item_knn_artifact"]["filename"])
            )
            if protocol == "frozen"
            else None
        )
        snapshot = Snapshot.build(events, shape, seconds(cutoff), codes, sim)
        if protocol == "refreshed":
            if (snapshot.history.sign() != seen.sign()).nnz:
                raise ValueError("Incorrect seen items")
            sparse.save_npz(work / "refreshed-knn.npz", snapshot.index.similarity)
            snapshot.index.save(
                work / "item-stats.npz", read(prepared / "item_ids.json")
            )
            results["stats_sha256"] = sha256(work / "item-stats.npz")
            results["refreshed_knn_sha256"] = sha256(work / "refreshed-knn.npz")
        measured = measure(snapshot, ranker, test, seen, cfg, selected)
        if protocol == "frozen":
            check_reference(measured, config["test"]["all"])
        results[protocol] = {
            "history_before": cutoff,
            "history_pairs": snapshot.history.nnz,
            "history_plays": int(snapshot.history.data.sum(dtype=np.float64)),
            "warm_items": int((snapshot.index.frequency > 0).sum()),
            **measured,
        }
        print(protocol, json.dumps(results[protocol], indent=2))
    write_json(work / "test_results.json", results)


def verify_bundle(reference, work, config, events, shape, codes):
    """Replay the exported scorer and compare two non-personalized trend lists."""
    prepared = reference.parent / "prepared"
    report = read(work / "test_results.json")
    if sha256(prepared / "test.npz") != report["test_sha256"]:
        raise ValueError("Wrong test split")
    index, ids, ranker = load_bundle(work)
    if ids != read(prepared / "item_ids.json"):
        raise ValueError("Track order changed")
    snapshot = Snapshot.build(events, shape, index.cutoff, codes, index.similarity)
    snapshot.index = index
    test = sparse.load_npz(prepared / "test.npz").tocsr()
    cfg = config["config"]
    replay = measure(snapshot, ranker, test, snapshot.history, cfg, "rerank")
    if replay["methods"] != report["refreshed"]["methods"]:
        raise ValueError("Saved ranking model did not reproduce")
    _, users = evaluation_users(test, cfg["seed"], cfg["eval_users"])
    popularity = {
        "popular_30d": np.where(index.month > 0, index.month, -np.inf),
        "popular_180d": np.where(index.recent > 0, index.recent, -np.inf),
    }
    trends, ndcg = evaluate(
        test, users, lambda _: popularity, index.all_items, snapshot.history, cfg["k"]
    )
    for name, row in trends.items():
        row["hit_users"] = int(np.count_nonzero(ndcg[name]))
        row["hit_rate"] = row["hit_users"] / len(users)
    result = {"reproduced": replay["methods"], "users": len(users), "trends": trends}
    write_json(work / "verification.json", result)
    print(json.dumps(result, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["select", "test", "verify"])
    parser.add_argument("reference", type=Path)
    parser.add_argument("work", type=Path)
    parser.add_argument("metadata_root", type=Path)
    args = parser.parse_args()
    reference, work, metadata = (
        args.reference,
        args.work,
        args.metadata_root / "id_information.csv",
    )
    config, events, shape, codes = load_context(reference, work, metadata)
    if args.mode == "select":
        end = seconds(config["data"]["split"]["validation_start"])
        ranker, folds = fit_ranker(
            events, shape, codes, end, config["config"]["seed"], work / "ranker.npz"
        )
        select(reference, work, metadata, config, events, shape, codes, ranker, folds)
    elif args.mode == "verify":
        verify_bundle(reference, work, config, events, shape, codes)
    else:
        test_selected(reference, work, metadata, config, events, shape, codes)


if __name__ == "__main__":
    with threadpool_limits(limits=1, user_api="blas"):
        main()
