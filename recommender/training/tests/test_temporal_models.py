import json

import numpy as np
import pytest
from implicit.cpu.als import AlternatingLeastSquares
from implicit.cpu.bpr import BayesianPersonalizedRanking
from scipy import sparse

from data_utils import sha256, write_json
from temporal_inference import demo, verify
from temporal_models import TemporalModels, save_components


@pytest.fixture
def bundle(tmp_path):
    # Warm tracks occupy non-adjacent columns 0 and 2. BPR uses a final bias.
    als = AlternatingLeastSquares(factors=2, num_threads=1, random_state=42)
    als.user_factors = np.array([[1, 0], [0, 1]], dtype=np.float32)
    als.item_factors = np.array([[2, 0], [99, 0], [1, 1], [0, 0]], dtype=np.float32)
    bpr = BayesianPersonalizedRanking(factors=1, num_threads=1, random_state=42)
    bpr.user_factors = np.array([[2, 1], [1, 1]], dtype=np.float32)
    bpr.item_factors = np.array([[1, -3], [2, 4]], dtype=np.float32)
    weights = {"als": 0.7, "content": 0.2, "popularity": 0.1}
    popularity = np.array([1, 0, 0.5, 0], dtype=np.float32)
    prepared = tmp_path / "prepared"
    prepared.mkdir()
    write_json(prepared / "item_ids.json", list("abcd"))
    sparse.save_npz(prepared / "genre.npz", sparse.csr_matrix([[1], [1], [0], [0]]))
    sparse.save_npz(
        prepared / "test.npz", sparse.csr_matrix([[0, 0, 0, 1], [0, 1, 0, 0]])
    )
    output = tmp_path / "models.json"
    manifest = save_components(output, prepared, als, bpr, popularity, weights)

    def save_matrix(filename, matrix):
        path = tmp_path / filename
        sparse.save_npz(path, sparse.csr_matrix(matrix, dtype=np.float32))
        return {"filename": filename, "sha256": sha256(path)}

    knn = save_matrix("knn.npz", [[1, 0, 0.3, 0]] + [[0] * 4] * 3)
    knn["prepared_files"] = {"item_ids.json": sha256(prepared / "item_ids.json")}
    tags = save_matrix("tags.npz", [[1], [0], [1], [0]])
    tags["genre_sha256"] = sha256(prepared / "genre.npz")
    write_json(
        output,
        {
            "inference": manifest,
            "item_knn_artifact": knn,
            "cold_content_artifact": tags,
            "data": {"training_users": 2, "catalog_tracks": 4},
            "config": {"hybrid_weights": weights},
        },
    )
    return output


def test_saved_models_preserve_scores_and_track_order(bundle):
    models, ids = TemporalModels.load(bundle)
    assert ids == list("abcd")
    scores = models.score(0, sparse.csr_matrix([[1, 0, 0, 0]]))
    assert len(scores) == 8
    np.testing.assert_allclose(scores["bpr"], [-1, -np.inf, 8, -np.inf])
    np.testing.assert_allclose(scores["als"], [1, -np.inf, 0.5, -np.inf])
    np.testing.assert_allclose(scores["hybrid_genre"], [1, 0.2, 0.4, -np.inf])
    np.testing.assert_allclose(scores["hybrid_tags"], [1, -np.inf, 0.6, -np.inf])
    result = demo(models, ids, None, 0, ["a"], 10)["top"]
    assert result["item_knn"][0]["track_id"] == "c"
    assert all(track["track_id"] != "a" for top in result.values() for track in top)
    with pytest.raises(ValueError, match="Unknown user"):
        demo(models, ids, None, -1, ["a"], 1)


def test_reject_corrupt_weights(bundle):
    (bundle.parent / "models-bpr.npz").write_bytes(b"truncated")
    with pytest.raises(ValueError, match="checksum mismatch"):
        TemporalModels.load(bundle)


def test_reject_wrong_hybrid_weights(bundle):
    report = json.loads(bundle.read_text())
    report["config"]["hybrid_weights"]["als"] = 0.5
    write_json(bundle, report)
    with pytest.raises(ValueError, match="Inconsistent hybrid"):
        TemporalModels.load(bundle)


def test_reject_different_test_split_before_evaluation(bundle):
    models, _ = TemporalModels.load(bundle)
    prepared = bundle.parent / "prepared"
    sparse.save_npz(prepared / "test.npz", sparse.eye(2, format="csr"))
    with pytest.raises(ValueError, match="checksum mismatch: test.npz"):
        verify(models, None, json.loads(bundle.read_text()), None, prepared)
