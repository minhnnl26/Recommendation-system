"""Compare ALS and hybrid settings using only train and validation matrices."""

import argparse
import itertools
import json
from pathlib import Path

import numpy as np
from scipy import sparse
from threadpoolctl import threadpool_limits

from train import evaluate, fit_als

VARIANTS = {
    "als": {"als": 1.0, "content": 0.0, "popularity": 0.0},
    "hybrid_50_40_10": {"als": 0.5, "content": 0.4, "popularity": 0.1},
    "hybrid_70_20_10": {"als": 0.7, "content": 0.2, "popularity": 0.1},
    "hybrid_30_60_10": {"als": 0.3, "content": 0.6, "popularity": 0.1},
    "hybrid_80_15_05": {"als": 0.8, "content": 0.15, "popularity": 0.05},
}


def compare(run: Path):
    config = json.loads((run / "config.json").read_text())
    train = sparse.load_npz(run / "prepared/train.npz").astype(np.float32)
    validation = sparse.load_npz(run / "prepared/validation.npz")
    genre = sparse.load_npz(run / "prepared/genre.npz")
    rows = []
    with threadpool_limits(limits=1, user_api="blas"):
        for factors, regularization in itertools.product((16, 32, 64), (0.05, 0.1)):
            settings = {
                **config,
                "factors": factors,
                "regularization": regularization,
                "use_gpu": False,
                "eval_users": train.shape[0],
            }
            model = fit_als(train, settings)
            result = evaluate(
                model, train, validation, None, genre, settings, variants=VARIANTS
            )["validation"]
            for method, metrics in result["methods"].items():
                rows.append(
                    {
                        "method": method,
                        "factors": factors,
                        "regularization": regularization,
                        "weights": VARIANTS[method],
                        "evaluated_users": result["evaluated_users"],
                        **metrics,
                    }
                )
    return sorted(
        rows,
        key=lambda row: (
            -row[f"ndcg_at_{config['k']}"],
            -row[f"recall_at_{config['k']}"],
            row["factors"],
            row["regularization"],
            row["method"],
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(compare(args.run), indent=2))
