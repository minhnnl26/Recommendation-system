"""Reserve an untouched cohort beyond both previously evaluated listener samples."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from scipy import sparse

from benchmark_rerank import read
from data_utils import sha256, write_json
from prepare import decompress
from replicate_rerank import disjoint_events
from temporal_context import counts, new_pairs, seconds


def reserve(base, source, out):
    prepared = base / "prepared"
    reference = read(base / "final_benchmark.json")
    split = reference["data"]["split"]
    digest = sha256(source)
    if digest != reference["data"]["source_sha256"][source.name]:
        raise ValueError("Timestamp file mismatch")
    for name in ("item_ids.json", "user_ids.json"):
        if (
            sha256(prepared / name)
            != reference["item_knn_artifact"]["prepared_files"][name]
        ):
            raise ValueError("Listener or item mapping mismatch")
    users = read(prepared / "user_ids.json")
    ids = read(prepared / "item_ids.json")
    size = len(users)
    out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out) as tmp:
        tsv = Path(tmp) / "source.tsv"
        print("Extracting verified timestamp source", flush=True)
        decompress(source, tsv)
        events = disjoint_events(
            tsv,
            users,
            ids,
            split["validation_start"],
            size,
            reference["config"]["seed"],
            offset=size,
        )
    cutoff = seconds(split["test_start"])
    past = {k: v[events["time"] < cutoff] for k, v in events.items()}
    shape = (size, len(ids))
    x = counts(past, shape, cutoff)
    y = new_pairs(x, counts(events, shape, int(events["time"].max()) + 1))
    if (x.getnnz(axis=1) == 0).any() or x.multiply(y).nnz:
        raise ValueError("Invalid external split")
    np.savez_compressed(out / "past.npz", **past)
    sparse.save_npz(out / "target.npz", y)
    write_json(
        out / "cohort.json",
        {
            "source_sha256": digest,
            "reference_sha256": sha256(base / "final_benchmark.json"),
            "past_sha256": sha256(out / "past.npz"),
            "target_sha256": sha256(out / "target.npz"),
            "users": size,
            "skipped_after_excluding_original": size,
            "cutoff": cutoff,
        },
    )
    print("New cohort prepared")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for arg in ("base", "source", "out"):
        cli.add_argument(arg, type=Path)
    reserve(**vars(cli.parse_args()))
