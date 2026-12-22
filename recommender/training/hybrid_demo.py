"""Run the validation-selected hybrid ranker on a synthetic history, entirely offline."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy import sparse

from data_utils import read_catalog, sha256
from hybrid_candidates import CHANNELS, COLUMNS, retrieve
from rerank_demo import load_bundle, profile


def fold_in(row, factors, alpha, regularization):
    """Solve the implicit-feedback ALS user step with item factors held fixed."""
    known = factors[row.indices].astype(np.float64)
    confidence = 1 + alpha * np.log1p(row.data.astype(np.float64))
    gram = (factors.T @ factors).astype(np.float64) + regularization * np.eye(
        factors.shape[1]
    )
    gram += known.T @ ((confidence - 1)[:, None] * known)
    user = np.linalg.solve(gram, known.T @ confidence)
    return factors @ user


def recommend(root, tracks, ages, limit=10, catalog=None):
    import lightgbm as lgb

    def read(name):
        return json.loads((root / name).read_text(encoding="utf-8"))

    config = read("demo.json")
    for key, digest in config["files"].items():
        if sha256(root / key) != digest:
            raise ValueError(f"Changed artifact {key}")
    index, ids, _ = load_bundle(root / "control")
    chosen = read("selection.json")
    obj, rounds = chosen["selected"].split("_")
    path = root / f"{obj}.txt"
    if sha256(path) != chosen["models"][obj]["sha256"]:
        raise ValueError("Changed model")
    model = lgb.Booster(model_file=str(path))
    if (
        model.current_iteration() != int(rounds)
        or tuple(model.feature_name()) != COLUMNS
    ):
        raise ValueError("Incompatible model")
    row, dates = profile(index, ids, tracks, ages)
    with np.load(root / "refit" / "als.npz", allow_pickle=False) as file:
        factors = file["item_factors"]
    genre = sparse.load_npz(root / "genre.npz").tocsr()
    if genre.shape[0] != len(ids) or len(factors) != len(ids):
        raise ValueError("Item mapping mismatch")
    als = fold_in(row, factors, config["alpha"], config["regularization"])
    items, x, flags = retrieve(index, row, dates, als, genre)
    output = {
        "model": chosen["selected"],
        "synthetic_history": tracks,
        "days_ago": ages,
        "candidates": len(items),
        "top": [],
    }
    if not len(items):
        return output
    values = model.predict(x, raw_score=True, num_threads=1)
    best = np.lexsort((items, -values))[:limit]
    contributions = model.predict(x[best], pred_contrib=True, num_threads=1)
    np.testing.assert_allclose(contributions.sum(axis=1), values[best], atol=1e-8)
    for j, parts in zip(best, contributions, strict=True):
        track = ids[items[j]]
        entry = {
            "track_id": track,
            "score": float(values[j]),
            "sources": [s for s, bit in CHANNELS.items() if flags[j] & bit],
            "baseline": float(parts[-1]),
            "largest_effects": {
                COLUMNS[i]: float(parts[i]) for i in np.argsort(-np.abs(parts[:-1]))[:3]
            },
        }
        if catalog and track in catalog:
            entry.update({key: catalog[track][key] for key in ("title", "artist")})
        output["top"].append(entry)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", nargs="?", type=Path, default=Path("."))
    options = parser.add_mutually_exclusive_group()
    options.add_argument(
        "--tracks", nargs="+", default=["WMPyZbE6EvI5f4wF", "aUK9S7VD2EMvvqXt"]
    )
    options.add_argument("--profile", choices=("pop", "rock"))
    parser.add_argument("--days-ago", nargs="+", type=int)
    parser.add_argument(
        "--limit", type=int, choices=range(1, 101), default=10, metavar="1-100"
    )
    parser.add_argument("--metadata-root", type=Path)
    args = parser.parse_args()
    if args.profile:
        examples = json.loads(
            (args.bundle / "profiles.json").read_text(encoding="utf-8")
        )
        args.tracks = examples[args.profile]["synthetic_history"]
    ages = args.days_ago or list(range(len(args.tracks), 0, -1))
    names = args.bundle / "demo_titles.json"
    catalog = (
        read_catalog(args.metadata_root)
        if args.metadata_root
        else (json.loads(names.read_text(encoding="utf-8")) if names.exists() else None)
    )
    print(
        json.dumps(
            recommend(args.bundle, args.tracks, ages, args.limit, catalog),
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
        )
    )
