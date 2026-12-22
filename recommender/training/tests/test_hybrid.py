import numpy as np
import pytest
from scipy import sparse

from hybrid_candidates import COLUMNS, Batch, retrieve
from hybrid_demo import fold_in
from hybrid_metrics import channel_ablations, measure
from replicate_rerank import disjoint_events
from temporal_ranking import DAY, Snapshot


def test_retrieval_cold_dedup_and_cutoff():
    data = {
        "listener": np.array([0, 1, 1, 1]),
        "track": np.array([0, 1, 2, 3]),
        "time": np.array([9, 9, 8, 10]) * DAY,
    }
    matrix = sparse.csr_matrix(
        [[1.0, 0.6, 0.3, 0], [0.6, 1.0, 0, 0], [0.3, 0, 1.0, 0], [0, 0, 0, 0]]
    )
    codes = (np.array([0, 1, 1, 0]), np.arange(4))
    snap = Snapshot.build(data, (2, 4), 10 * DAY, codes, matrix)
    genre = sparse.csr_matrix([[1.0, 0], [1.0, 0], [0, 1.0], [1.0, 0]])
    args = (
        snap.index,
        snap.history[0],
        snap.last[:1],
        np.array([3.0, 1.0, 1.0, 4.0]),
        genre,
    )
    ids, x, flags = retrieve(*args)
    assert ids.tolist() == [1, 2, 3]
    assert flags.tolist() == [15, 11, 4]
    assert x.shape == (3, len(COLUMNS)) and np.isfinite(x).all()
    assert x[2, 6] == 0 and x[2, 0] == 0
    _, old_ids, old = snap.candidates(0, [0])
    np.testing.assert_array_equal(ids[flags & 1 > 0], old_ids)
    np.testing.assert_array_equal(x[flags & 1 > 0, :20], old)
    with pytest.raises(ValueError, match="cutoff"):
        retrieve(args[0], args[1], np.array([10 * DAY]), *args[3:])


def test_paired_metric_counts_missed_truth_and_empty_lists():
    batch = Batch(
        np.ones((2, len(COLUMNS))),
        np.array([3, 4]),
        np.array([3, 2], dtype="uint8"),
        np.array([True, False]),
        np.array([2, 0]),
        np.array([3, 1]),
        np.array([0, 0]),
    )
    scores = np.array([0.5, 0.5])
    metric, ndcg = measure(batch, scores, 9, 2)
    np.testing.assert_allclose(ndcg, [1 / (1 + 1 / np.log2(3)), 0])
    assert metric["precision"] == 0.25 and metric["hit_rate"] == 0.5
    assert metric["recall"] == 1 / 6 and metric["candidate_recall_micro"] == 0.25
    removed = channel_ablations(batch, scores, 9, 2)
    assert removed["als"]["candidates"] == 1 and removed["als"]["hits"] == 1
    assert removed["knn"]["candidates"] == 2


def test_synthetic_user_implicit_objective():
    x = sparse.csr_matrix([[0, 2.0, 1.0]])
    f = np.array([[1.0, 0], [0, 1], [1.0, 1.0]])
    c = 1 + 20 * np.log1p(x.toarray()[0])
    expected = np.linalg.solve(
        f.T @ np.diag(c) @ f + 0.05 * np.eye(2), f.T @ (c * np.array([0.0, 1.0, 1.0]))
    )
    np.testing.assert_allclose(fold_in(x, f, 20, 0.05), f @ expected)


def test_reserved_cohort_skips_the_first_replication(tmp_path):
    path = tmp_path / "time.tsv"
    path.write_text(
        "user_id\ttrack_id\ttimestamp\n"
        + "".join(f"{name}\t{name}\t2016-04-12 00:00:00\n" for name in "ABCDE")
    )
    args = (path, ["A"], list("ABCDE"), "2017-03-10 07:37:21+00:00", 2, 42)
    a = set(disjoint_events(*args)["track"])
    b = set(disjoint_events(*args, offset=2)["track"])
    assert a.isdisjoint(b) and a | b == {1, 2, 3, 4}
