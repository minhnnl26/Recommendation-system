"""Select tree objective and round count on validation, then lock the models."""

import gc

import lightgbm as lgb
import numpy as np

from benchmark_rerank import read
from data_utils import sha256, write_json
from hybrid_candidates import COLUMNS, Batch
from hybrid_metrics import channel_ablations, control_scores, measure
from prepare_hybrid import arguments

ROUNDS = (40, 80, 120, 160)
# Feature tests keep all candidates, including the ones brought by the excluded channel.
REMOVE = {
    "knn": [0, 1, 2, 3, 4],
    "als": [20],
    "content": [13, 14, 15, 16, 17, 21, 22, 23, 24, 25, 26, 30, 31],
    "trending": [4, 5, 7, 8, 9, 11, 12, 26, 27, 28, 29, 31],
}


def fit(features, labels, groups, cols, objective, rounds, seed):
    params = {
        "objective": objective,
        "learning_rate": 0.05,
        "num_leaves": 15,
        "min_data_in_leaf": 100,
        "lambda_l2": 2.0,
        "seed": seed,
        "num_threads": 4,
        "deterministic": True,
        "force_col_wise": True,
        "verbosity": -1,
    }
    if objective == "lambdarank":
        params.update(lambdarank_truncation_level=13, eval_at=[10])
    ds = lgb.Dataset(
        features[:, cols],
        label=labels,
        group=groups[groups > 0] if objective == "lambdarank" else None,
        feature_name=[COLUMNS[i] for i in cols],
    )
    return lgb.train(params, ds, num_boost_round=rounds)


def select(base, previous, metadata, output):
    spec = read(output / "batches.json")
    if (
        tuple(spec["columns"]) != COLUMNS
        or sha256(previous / "ranker.npz") != spec["files"]["ranker"]
    ):
        raise ValueError("Changed features or control")
    for name, row in spec["batches"].items():
        if sha256(output / (name + ".npz")) != row["sha256"]:
            raise ValueError("Batch mismatch")
    train = [Batch.read(output / (name + ".npz")) for name in ("fold0", "fold1")]
    x, y, groups = [
        np.concatenate([getattr(b, field) for b in train])
        for field in ("features", "labels", "groups")
    ]
    del train
    print("Training", x.shape, int(y.sum()), len(groups))
    val = Batch.read(output / "validation.npz")
    n, k = spec["catalog"], spec["k"]
    seed = spec["seed"]
    baseline = control_scores(val, previous / "ranker.npz")
    metrics = {"control": measure(val, baseline, n, k)[0]}
    reference = read(previous / "selection.json")["validation"]["methods"]["rerank"]
    np.testing.assert_allclose(
        metrics["control"]["ndcg"], reference["ndcg"], atol=1e-12
    )
    models = {}
    columns = list(range(len(COLUMNS)))
    for obj in ("lambdarank", "binary"):
        model = fit(x, y, groups, columns, obj, max(ROUNDS), seed)
        for rounds in ROUNDS:
            s = model.predict(val.features, num_iteration=rounds, num_threads=4)
            row = measure(val, s, n, k)[0]
            print(obj, rounds, row["ndcg"], row["precision"])
            metrics[f"{obj}_{rounds}"] = row
        chosen = max(ROUNDS, key=lambda r: metrics[f"{obj}_{r}"]["ndcg"])
        path = output / f"{obj}.txt"
        model.save_model(str(path), num_iteration=chosen)
        models[obj] = {"rounds": chosen, "sha256": sha256(path)}
        del model
        gc.collect()
    best = max(metrics, key=lambda name: metrics[name]["ndcg"])
    challenger = max(list(metrics)[1:], key=lambda name: metrics[name]["ndcg"])
    obj, rounds = challenger.split("_")
    print("Best", best)
    selected = lgb.Booster(model_file=str(output / f"{obj}.txt"))
    s = selected.predict(val.features, num_threads=4)
    np.testing.assert_allclose(
        measure(val, s, n, k)[0]["ndcg"], metrics[challenger]["ndcg"], atol=1e-12
    )
    ablations = {}
    for name, remove in REMOVE.items():
        keep = [i for i in columns if i not in remove]
        model = fit(x, y, groups, keep, obj, int(rounds), seed)
        p = model.predict(val.features[:, keep], num_threads=4)
        ablations[name] = measure(val, p, n, k)[0]
        print("Without", name, ablations[name]["ndcg"])
        del model
        gc.collect()
    write_json(
        output / "selection.json",
        {
            "batches_sha256": sha256(output / "batches.json"),
            "selected": best,
            "challenger": challenger,
            "models": models,
            "lightgbm": lgb.__version__,
            "metric": "mean NDCG@10 over all validation users, using all new tracks for IDCG",
            "validation": metrics,
            "remove_features": ablations,
            "remove_channels": channel_ablations(val, s, n, k),
            "validation_truth": int(val.truth.sum()),
            "validation_cold": int(val.cold.sum()),
            "removed_columns": {
                key: [COLUMNS[i] for i in ids] for key, ids in REMOVE.items()
            },
        },
    )


if __name__ == "__main__":
    select(**vars(arguments(__doc__)))
