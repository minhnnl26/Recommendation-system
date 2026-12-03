import numpy as np
from scipy import sparse

from benchmark_temporal import evaluate, paired_interval, top_items
from data_utils import read_catalog
from item_knn import cold_content_scores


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


def test_cold_fusion_scales_only_over_cold_candidates():
    candidates = np.array([False, True, True, True])
    genre = np.array([50, 0.8, 0.2, 0.0], dtype=np.float32)
    tags = np.array([80, 0.0, 0.5, 0.0], dtype=np.float32)
    scores = cold_content_scores(genre, tags, candidates)
    assert top_items(scores["content_genre"], candidates, [], 3).tolist() == [1, 2]
    assert top_items(scores["genre50_tags50"], candidates, [], 3).tolist() == [2, 1]
    assert not np.isfinite(scores["genre50_tags50"][3])


def test_catalog_keeps_literal_quotes_in_tab_separated_titles(tmp_path):
    (tmp_path / "id_information.csv").write_text(
        "id\tartist\tsong\talbum_name\n"
        'id1\tArtist\t"Round Midnight\tAlbum\n'
        "id2\tAnother Artist\tA Song\tAnother Album\n",
        encoding="utf-8",
    )
    catalog = read_catalog(tmp_path)
    assert catalog["id1"]["title"] == '"Round Midnight'
    assert catalog["id2"]["artist"] == "Another Artist"
