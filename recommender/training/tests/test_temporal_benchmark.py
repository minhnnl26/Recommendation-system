import numpy as np
from scipy import sparse

from benchmark_temporal import evaluate, paired_interval, top_items


def test_top_items_respects_candidates_history_and_bpr_scores():
    scores = np.array([10.0, 8.0, -0.2, -0.3, -0.3, -np.inf])
    allowed = np.array([True, False, True, True, True, True])
    result = top_items(scores, allowed, np.array([0]), k=2)

    assert result.tolist() == [2, 3]
    assert allowed[0]


def test_evaluation_excludes_prior_pairs_and_uses_all_relevant_items():
    target = sparse.csr_matrix([[0, 0, 1, 1]])
    seen = sparse.csr_matrix([[1, 0, 0, 0]])

    def score_user(_user):
        return {"method": np.array([99, 0, 1, 2])}

    results, by_user = evaluate(
        target, [0], score_user, np.array([True, True, True, False]), seen, k=2
    )

    assert results["method"]["recall"] == 0.5
    assert results["method"]["precision"] == 0.5
    assert results["method"]["mrr"] == 1.0
    assert 0 < by_user["method"][0] < 1


def test_paired_interval_uses_matched_user_scores():
    scores = {"hybrid": [0.5, 0.75], "als": [0.25, 0.5]}
    assert paired_interval(scores, "hybrid", "als", seed=42) == {
        "mean": 0.25,
        "lower_95": 0.25,
        "upper_95": 0.25,
    }
