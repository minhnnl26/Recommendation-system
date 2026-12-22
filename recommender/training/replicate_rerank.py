"""Evaluate a fixed ranker on disjoint listeners at the same two UTC cutoffs."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
import numpy as np
from threadpoolctl import threadpool_limits

from benchmark_rerank import measure, read
from data_utils import read_catalog, sha256, write_json
from prepare import decompress
from temporal_context import counts, new_pairs, seconds
from temporal_ranking import Snapshot, TreeScores, artist_codes


def disjoint_events(tsv, original_users, ids, start, size, seed, offset=0):
    """Skip earlier replication cohorts in the deterministic pre-validation order."""
    with duckdb.connect() as db:
        db.execute("SET threads = 4")
        db.execute("SET memory_limit = '3GB'")
        db.execute("SET TimeZone = 'UTC'")
        db.execute(
            "CREATE TABLE old AS SELECT unnest(?::VARCHAR[]) AS user_id",
            [original_users],
        )
        db.execute(
            """CREATE TABLE tracks AS SELECT unnest(?::VARCHAR[]) AS track_id,
            generate_subscripts(?::VARCHAR[],1)::INTEGER - 1 AS track""",
            [ids, ids],
        )
        db.execute(
            """CREATE TABLE cohort AS
            WITH ids AS (
              SELECT DISTINCT user_id
              FROM read_csv(?, delim='\t', header=true, all_varchar=true, quote='',escape='')
              ANTI JOIN old USING (user_id)
              WHERE timestamp < ?
            ), sample AS (
              SELECT user_id FROM ids
              ORDER BY sha256(? || ':' || user_id),user_id LIMIT ? OFFSET ?
            )
            SELECT user_id, (row_number() OVER (ORDER BY user_id) - 1)::INTEGER AS listener FROM sample
        """,
            [str(tsv), start[:19], str(seed), size, offset],
        )
        n, overlap = db.execute("""SELECT count(*),count(old.user_id)
            FROM cohort LEFT JOIN old USING(user_id)""").fetchone()
        if n != size or overlap:
            raise ValueError("Missing users or cohort overlap")
        print(f"Selected {n} distinct listeners, overlap {overlap}", flush=True)
        return db.execute(
            """
            WITH chosen AS (
                SELECT listener, track_id, CAST(timestamp AS TIMESTAMP) AS played
                FROM read_csv(?, delim='\t', header=true, all_varchar=true, quote='',escape='')
                JOIN cohort USING(user_id)
            )
            SELECT listener, track, epoch(played)::BIGINT AS time
            FROM chosen JOIN tracks USING(track_id)
            ORDER BY time, listener, track
        """,
            [str(tsv)],
        ).fetchnumpy()


def replicate(reference, work, metadata_root, source, tsv):
    config = read(reference)
    split = config["data"]["split"]
    prepared = reference.parent / "prepared"
    selection = read(work / "selection.json")
    if (
        sha256(work / "ranker.npz") != selection["ranker_sha256"]
        or sha256(reference) != selection["report_sha256"]
        or sha256(metadata_root / "id_information.csv") != selection["metadata_sha256"]
        or sha256(source) != config["data"]["source_sha256"][source.name]
    ):
        raise ValueError("Different model, data or reference")
    for file in ("user_ids.json", "item_ids.json"):
        if (
            sha256(prepared / file)
            != config["item_knn_artifact"]["prepared_files"][file]
        ):
            raise ValueError("Mapping mismatch")
    users, ids = read(prepared / "user_ids.json"), read(prepared / "item_ids.json")
    codes = artist_codes(ids, read_catalog(metadata_root))
    shape = (len(users), len(ids))
    cfg = config["config"]
    ranker = TreeScores.load(work / "ranker.npz")
    with TemporaryDirectory(dir=work) as scratch:
        if tsv is None:
            tsv = Path(scratch) / "source.tsv"
            decompress(source, tsv)
        events = disjoint_events(
            tsv, users, ids, split["validation_start"], len(users), cfg["seed"]
        )
    end = seconds(split["test_start"])
    past = {k: v[events["time"] < end] for k, v in events.items()}
    seen = counts(past, shape, end)
    target = new_pairs(seen, counts(events, shape, int(events["time"].max()) + 1))
    result = {
        "selection_sha256": sha256(work / "selection.json"),
        "users_sampled": len(users),
        "overlap": 0,
        "test_pairs": target.nnz,
        "eligible_users": int(np.count_nonzero(target.getnnz(axis=1))),
        "pre_test_plays": len(past["time"]),
    }
    for mode, boundary in (("frozen", "validation_start"), ("refreshed", "test_start")):
        snapshot = Snapshot.build(past, shape, seconds(split[boundary]), codes)
        result[mode] = measure(
            snapshot, ranker, target, seen, cfg, selection["validation"]["selected"]
        )
        print(mode, json.dumps(result[mode], indent=2), flush=True)
    write_json(work / "replication.json", result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("work", type=Path)
    parser.add_argument("metadata_root", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("--timestamp-tsv", type=Path)
    args = parser.parse_args()
    with threadpool_limits(limits=1, user_api="blas"):
        replicate(
            args.reference,
            args.work,
            args.metadata_root,
            args.source,
            args.timestamp_tsv,
        )
