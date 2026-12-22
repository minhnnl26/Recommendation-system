import numpy as np
import pytest
from scipy import sparse
from sklearn.ensemble import HistGradientBoostingClassifier

from replicate_rerank import disjoint_events
from rerank_demo import recommend
from temporal_context import counts, new_pairs, seconds
from temporal_ranking import DAY, FEATURES, ItemIndex, Snapshot, TreeScores


@pytest.fixture
def timeline():
    return {
        "listener": np.array([0, 1, 0, 0, 1, 0, 0]),
        "track": np.array([1, 2, 1, 0, 3, 2, 1]),
        "time": np.array([50, 100, 200, 250, 270, 300, 310]) * DAY,
    }


def build(events):
    codes = (np.array([0, 0, 1, 1]), np.arange(4))
    sim = sparse.csr_matrix(
        [[1, 0.2, 0.1, 0.2], [0.2, 1, 0.6, 0.8], [0.1, 0.6, 1, 0.4], [0.2, 0.8, 0.4, 1]]
    )
    return Snapshot.build(events, (2, 4), 300 * DAY, codes, sim)


def test_strict_cutoff_and_asof_counts(timeline):
    snap = build(timeline)
    np.testing.assert_array_equal(snap.history.toarray(), [[1, 2, 0, 0], [0, 0, 1, 1]])
    np.testing.assert_array_equal(snap.last // DAY, [250, 200, 100, 270])
    np.testing.assert_array_equal(snap.index.recent, [1, 1, 0, 1])
    np.testing.assert_array_equal(snap.index.month, [0, 0, 0, 1])
    target = new_pairs(snap.history, counts(timeline, (2, 4), 311 * DAY))
    np.testing.assert_array_equal(target.toarray(), [[0, 0, 1, 0], [0, 0, 0, 0]])
    before = build({k: v[:-2] for k, v in timeline.items()})
    _, items, features = snap.candidates(0, [0, 1, 3])
    assert items.tolist() == [2] and features.shape == (1, len(FEATURES))
    np.testing.assert_array_equal(features, before.candidates(0, [0, 1, 3])[2])


def test_portable_index_and_inference(tmp_path, timeline):
    snap = build(timeline)
    index = snap.index
    path = tmp_path / "stats.npz"
    index.save(path, list("abcd"))
    recovered, ids = ItemIndex.load(path, index.similarity)
    with np.load(path, allow_pickle=False) as bundle:
        assert not {"user_ids", "history", "listener", "last"}.intersection(
            bundle.files
        )
    _, items, expected = snap.candidates(0, [0, 1])
    _, other, actual = recovered.shortlist(snap.history[0], snap.last[:2], [0, 1])
    np.testing.assert_array_equal(items, other)
    np.testing.assert_array_equal(actual, expected)
    ranker = TreeScores(0.0, np.zeros((1, 1, 5)))
    result = recommend((recovered, ids, ranker), ["a", "b", "b"], [0, 2, 10])
    assert [r["track_id"] for r in result["rerank"]] == ["c", "d"]
    with pytest.raises(ValueError, match="cutoff"):
        recovered.shortlist(snap.history[0], np.array([1, index.cutoff]), [0, 1])


def test_export_reproduces_tree_scores(tmp_path):
    data = (
        np.random.default_rng(42).normal(size=(240, len(FEATURES))).astype(np.float32)
    )
    model = HistGradientBoostingClassifier(
        max_iter=8, max_depth=3, random_state=42
    ).fit(data, data[:, 0] + data[:, 1] > 0)
    path = tmp_path / "ranker.npz"
    TreeScores.from_estimator(model).save(path)
    result = TreeScores.load(path).predict(data)
    np.testing.assert_allclose(
        result, model.decision_function(data), rtol=0, atol=1e-12
    )


def test_replication_sample_has_no_original_or_future_only_users(tmp_path):
    path = tmp_path / "sample.tsv"
    path.write_text(
        "user_id\ttrack_id\ttimestamp\n"
        "original\tA\t2016-01-02 00:00:00\n"
        "new\tB\t2016-01-02 00:00:00\n"
        "new\tC\t2017-01-02 00:00:00\n"
        "future\tA\t2017-01-01 00:00:00\n"
    )
    cut = "2017-01-01 00:00:00+00:00"
    events = disjoint_events(path, ["original"], list("ABC"), cut, 1, 42)
    assert events["track"].tolist() == [1, 2]
    assert events["time"][0] < seconds(cut) < events["time"][1]
