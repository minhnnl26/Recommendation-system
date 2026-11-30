"""Compare content features on a prepared recommendation run's validation split."""

import argparse
import ast
import bz2
import json
from pathlib import Path

import numpy as np
from implicit.cpu.als import AlternatingLeastSquares
from scipy import sparse
from sklearn.feature_extraction.text import TfidfTransformer
from threadpoolctl import threadpool_limits

from data_utils import load_features, normalize_rows, sha256
from train import evaluate


def load_tags(path: Path, item_ids: list[str]):
    item_index = {item: index for index, item in enumerate(item_ids)}
    tag_index = {}
    rows, columns, weights = [], [], []
    with bz2.open(path, "rt", encoding="utf-8") as stream:
        if next(stream).strip() != "id\t(tag, weight)":
            raise ValueError("Expected the Onion tag dictionary TSV")
        for line in stream:
            item, tags = line.rstrip("\n").split("\t", 1)
            if item not in item_index:
                continue
            for tag, weight in ast.literal_eval(tags).items():
                if weight <= 0:
                    continue
                rows.append(item_index[item])
                columns.append(tag_index.setdefault(tag, len(tag_index)))
                weights.append(weight)
    matrix = sparse.csr_matrix(
        (np.asarray(weights, dtype=np.float32), (rows, columns)),
        shape=(len(item_ids), len(tag_index)),
    )
    return TfidfTransformer().fit_transform(matrix)


def compare(run: Path, feature_paths: list[Path]) -> dict:
    prepared = run / "prepared"
    config = json.loads((run / "config.json").read_text())
    item_ids = json.loads((prepared / "item_ids.json").read_text())
    train = sparse.load_npz(prepared / "train.npz")
    validation = sparse.load_npz(prepared / "validation.npz")
    variants = {
        "content": {"als": 0, "content": 1, "popularity": 0},
        "hybrid": config["hybrid_weights"],
    }
    genre_path = prepared / "genre.npz"
    sources = {"genre": genre_path, **{path.name: path for path in feature_paths}}
    results = {}
    with threadpool_limits(limits=1, user_api="blas"):
        model = AlternatingLeastSquares.load(run / "model/als.npz")
        for name, path in sources.items():
            if name == "genre":
                features = sparse.load_npz(path)
            elif name == "id_tags_dict.tsv.bz2":
                features = load_tags(path, item_ids)
            else:
                values, _ = load_features(path, item_ids)
                features = normalize_rows(values)
            metrics = evaluate(
                model, train, validation, None, features, config, variants=variants
            )["validation"]
            results[name] = {
                "dimensions": features.shape[1],
                "tracks_with_features": int((features.getnnz(axis=1) > 0).sum()),
                "source_sha256": sha256(path),
                **metrics,
            }
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("features", type=Path, nargs="+")
    args = parser.parse_args()
    print(json.dumps(compare(args.run, args.features), indent=2))
