"""Recover event times for the original temporal cohort. Never retain test events."""

import argparse
import json
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
import numpy as np
from scipy import sparse

from data_utils import sha256, write_json
from prepare import decompress


def seconds(timestamp):
    stamp = datetime.fromisoformat(timestamp)
    if stamp.tzinfo is None:
        raise ValueError("Cutoffs must have a timezone")
    return int(stamp.timestamp())


def counts(events, shape, cutoff):
    take = events["time"] < cutoff
    return sparse.csr_matrix(
        (
            np.ones(take.sum(), dtype=np.float32),
            (events["listener"][take], events["track"][take]),
        ),
        shape=shape,
    )


def new_pairs(before, after):
    """Only events on previously unseen tracks, keeping play counts."""
    result = after - after.multiply(before.sign())
    result.eliminate_zeros()
    return result.tocsr()


def check_context(events, prepared, split):
    train = sparse.load_npz(prepared / "train.npz").tocsr()
    validation = sparse.load_npz(prepared / "validation.npz").tocsr()
    end = seconds(split["test_start"])
    if not len(events["time"]) or events["time"].max() >= end:
        raise ValueError("Empty history or events past the cutoff")
    original = counts(events, train.shape, seconds(split["validation_start"]))
    if (original != train).nnz:
        raise ValueError("Training counts differ from the reference")
    recent = counts(events, train.shape, end)
    if (new_pairs(original, recent) != validation).nnz:
        raise ValueError("Validation pairs differ from the reference")


def extract(report_path, output, source, tsv=None):
    report = json.loads(report_path.read_text())
    prepared = report_path.parent / "prepared"
    split = report["data"]["split"]
    if split["kind"] != "global_temporal":
        raise ValueError("A global temporal split is required")
    if sha256(source) != report["data"]["source_sha256"][source.name]:
        raise ValueError("Wrong timestamp file")
    for name, expected in report["item_knn_artifact"]["prepared_files"].items():
        if sha256(prepared / name) != expected:
            raise ValueError(f"Unexpected split file: {name}")
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output) as scratch, duckdb.connect() as db:
        if tsv is None:
            tsv = Path(scratch) / "timestamp.tsv"
            decompress(source, tsv)
        db.execute("SET threads = 4")
        db.execute("SET memory_limit = '3GB'")
        db.execute("SET TimeZone = 'UTC'")
        for key, column in (("user", "listener"), ("item", "track")):
            ids = json.loads((prepared / f"{key}_ids.json").read_text())
            db.execute(
                f"CREATE TABLE {key}_map AS SELECT unnest(?::VARCHAR[]) AS {key}_id, "
                f"generate_subscripts(?::VARCHAR[],1)::INTEGER - 1 AS {column}",
                [ids, ids],
            )
        print("Reading only the sampled listeners before test", flush=True)
        events = db.execute(
            """
            WITH cohort AS (
                SELECT listener, track_id, CAST(timestamp AS TIMESTAMP) AS played
                FROM read_csv(?, delim='\t', header=true, all_varchar=true, quote='', escape='')
                JOIN user_map USING (user_id)
            )
            SELECT listener, track, epoch(played)::BIGINT AS time
            FROM cohort JOIN item_map ON cohort.track_id=item_map.item_id
            WHERE played < ?::TIMESTAMPTZ
            ORDER BY time, listener, track
        """,
            [str(tsv), split["test_start"]],
        ).fetchnumpy()
    check_context(events, prepared, split)
    path = output / "past.npz"
    np.savez_compressed(path, **events)
    write_json(
        output / "past.json",
        {
            "report_sha256": sha256(report_path),
            "past_sha256": sha256(path),
            "events": len(events["time"]),
            "before": split["test_start"],
        },
    )
    print(f"Matched training and validation. Saved {len(events['time'])} past events.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument(
        "--timestamp-tsv", type=Path, help="Already decompressed original TSV"
    )
    args = parser.parse_args()
    extract(args.report, args.output, args.source, args.timestamp_tsv)
