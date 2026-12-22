"""Create a private, portable ZIP from an explicit allowlist, without event logs."""

import csv
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from benchmark_rerank import read
from data_utils import read_catalog, sha256, write_json
from hybrid_demo import recommend
from prepare_hybrid import arguments
from rerank_demo import load_bundle


def export_csv(output):
    results = read(output / "results.json")
    refit = read(output / "refit" / "results.json")
    if (
        refit["test_sha256"] != results["primary"]["test_sha256"]
        or refit["users"] != results["primary"]["users"]
    ):
        raise ValueError("Mismatched test split")
    columns = [
        "ndcg",
        "precision",
        "recall",
        "hit_rate",
        "hit_users",
        "hits",
        "mrr",
        "coverage",
        "candidates",
        "retrieved",
        "candidate_recall_micro",
        "cold_retrieved",
        "cold_slots",
        "cold_hits",
    ]
    with (output / "metrics.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["cohort", "users", "k", "model", *columns])
        for cohort in ("primary", "external"):
            group = results[cohort]
            methods = dict(group["methods"])
            if cohort == "primary":
                methods.update(refit["methods"])
            for name, row in methods.items():
                writer.writerow(
                    [
                        cohort,
                        group["users"],
                        results["k"],
                        name,
                        *[row.get(k, "") for k in columns],
                    ]
                )


def prepare_demo(root, base, previous, metadata, output):
    cfg = read(base / "final_benchmark.json")["config"]
    spec = read(output / "batches.json")
    results = read(output / "results.json")
    if (
        sha256(output / "selection.json") != results["selection_sha256"]
        or sha256(base / "prepared/genre.npz") != spec["files"]["genre"]
    ):
        raise ValueError("Results mismatch")
    (root / "control").mkdir()
    (root / "refit").mkdir()
    for name in (
        "selection.json",
        "test_results.json",
        "item-stats.npz",
        "refreshed-knn.npz",
        "ranker.npz",
    ):
        copyfile(previous / name, root / "control" / name)
    for name in (
        "results.json",
        "selection.json",
        "batches.json",
        "metrics.csv",
        "lambdarank.txt",
        "binary.txt",
    ):
        copyfile(output / name, root / name)
    refit = read(output / "refit/manifest.json")
    if sha256(output / "refit/manifest.json") != results["refit_sha256"]:
        raise ValueError("Refit mismatch")
    for key, value in refit["files"].items():
        if sha256(output / "refit" / key) != value:
            raise ValueError("Changed weights")
    for name in (
        "results.json",
        "manifest.json",
        "als.npz",
        "bpr.npz",
        "warm.npy",
        "neumf.pt",
    ):
        copyfile(output / "refit" / name, root / "refit" / name)
    copyfile(base / "prepared" / "genre.npz", root / "genre.npz")
    copyfile(output / "external/cohort.json", root / "cohort.json")
    write_json(
        root / "demo.json",
        {
            "alpha": cfg["alpha"],
            "regularization": cfg["regularization"],
            "files": {
                key: sha256(root / key)
                for key in (
                    "selection.json",
                    "refit/als.npz",
                    "genre.npz",
                    "control/test_results.json",
                )
            },
        },
    )
    catalog = read_catalog(metadata)
    example = read(previous / "demo_ids.json")
    tracks = example["synthetic_history"]
    demo = recommend(root, tracks, example["days_ago"], catalog=catalog)
    entries = [row["track_id"] for row in demo["top"]]
    if len(set(entries)) != 10 or set(entries) & set(tracks):
        raise ValueError("Invalid Top 10")
    # Contrast equally long simulated histories, with popularity measured before test.
    index, ids, _ = load_bundle(root / "control")
    show = set(tracks + entries)
    examples = {}
    for key, artists in (
        ("pop", ("Taylor Swift", "Katy Perry")),
        ("rock", ("Metallica", "Linkin Park")),
    ):
        history = []
        for artist in artists:
            matches = [
                i
                for i, t in enumerate(ids)
                if catalog[t]["artist"] == artist and index.frequency[i]
            ]
            popular = sorted(matches, key=lambda i: (-index.frequency[i], i))[:4]
            if len(popular) != 4:
                raise ValueError(f"Insufficient examples for {artist}")
            history.extend(ids[i] for i in popular)
        example = recommend(root, history, list(range(8, 0, -1)), catalog=catalog)
        examples[key] = example
        show.update(history)
        show.update(t["track_id"] for t in example["top"])
    write_json(root / "profiles.json", examples)
    write_json(output / "profiles.json", examples)
    write_json(
        root / "demo_titles.json",
        {t: {k: catalog[t][k] for k in ("title", "artist")} for t in sorted(show)},
    )
    write_json(root / "top10.json", demo)
    write_json(output / "top10.json", demo)


def package(base, previous, metadata, output):
    export_csv(output)
    dest = output.parent / "GuiNhom17"
    dest.mkdir(parents=True, exist_ok=True)
    src = Path(__file__).resolve().parent
    with TemporaryDirectory(dir=output) as tmp:
        root = Path(tmp)
        prepare_demo(root, base, previous, metadata, output)
        for name in (
            "data_utils",
            "hybrid_candidates",
            "hybrid_demo",
            "rerank_demo",
            "item_knn",
            "temporal_ranking",
            "neumf",
        ):
            copyfile(src / (name + ".py"), root / (name + ".py"))
        (root / "requirements.txt").write_text(
            "numpy==1.26.4\nscipy==1.13.1\nlightgbm==4.6.0\n"
        )
        copyfile(
            src.parents[1] / "docs/experiments/HYBRID_RANKING.md", root / "README.md"
        )
        # Experiment scripts are separate from the three-dependency inference demo.
        code = root / "training"
        code.mkdir()
        for name in (
            "benchmark_neumf",
            "benchmark_rerank",
            "benchmark_temporal",
            "compare_content",
            "data_utils",
            "evaluate_hybrid",
            "final_cohort",
            "hybrid_candidates",
            "hybrid_demo",
            "hybrid_metrics",
            "item_knn",
            "neumf",
            "package_hybrid",
            "predict",
            "prepare",
            "prepare_hybrid",
            "refit_baselines",
            "replicate_rerank",
            "rerank_demo",
            "select_hybrid",
            "temporal_context",
            "temporal_inference",
            "temporal_metrics",
            "temporal_models",
            "temporal_ranking",
            "train",
        ):
            path = src / (name + ".py")
            copyfile(path, code / path.name)
        for name in ("pyproject.toml", "uv.lock"):
            copyfile(src / name, code / name)
        with ZipFile(
            dest / "Nhom17_Hybrid_LambdaRank.zip",
            "w",
            compression=ZIP_DEFLATED,
            compresslevel=5,
        ) as z:
            for path in sorted(root.rglob("*")):
                if path.is_file():
                    z.write(
                        path, Path("Nhom17_Hybrid_LambdaRank") / path.relative_to(root)
                    )


if __name__ == "__main__":
    package(**vars(arguments(__doc__)))
