import hashlib
import json

import pytest
from fastapi.testclient import TestClient

from app.research_demo import app


@pytest.fixture
def als_run(tmp_path, monkeypatch):
    np = pytest.importorskip("numpy")
    sparse = pytest.importorskip("scipy.sparse")
    als = pytest.importorskip("implicit.cpu.als")

    run = tmp_path / "run"
    prepared = run / "prepared"
    prepared.mkdir(parents=True)
    (run / "model").mkdir()
    train = sparse.csr_matrix([[3, 0, 0, 0], [3, 2, 1, 0]], dtype=np.float32)
    genre = sparse.csr_matrix([[1, 0], [1, 0], [0, 1], [0, 1]], dtype=np.float32)
    sparse.save_npz(prepared / "train.npz", train)
    sparse.save_npz(prepared / "genre.npz", genre)
    model = als.AlternatingLeastSquares(
        factors=2, iterations=2, random_state=42, num_threads=1
    )
    model.fit(train, show_progress=False)
    model.save(run / "model/als.npz")

    items = ["TrackA", "TrackB", "TrackC", "TrackD"]
    config = {
        "alpha": 20,
        "factors": 2,
        "hybrid_weights": {"als": 0.5, "content": 0.4, "popularity": 0.1},
    }
    files = {
        "config.json": config,
        "prepared/user_ids.json": ["Sample1", "Sample2"],
        "prepared/item_ids.json": items,
        "prepared/catalog.json": {item: {"title": None} for item in items},
        "prepared/genre_names.json": ["rock", "pop"],
        "prepared/manifest.json": {
            "schema_version": 1,
            "training_users": 2,
            "catalog_tracks": 4,
            "pairs": {"train": 4},
            "catalog_source": "onion",
            "split": {"kind": "hash_leave_two_out"},
        },
    }
    for relative, value in files.items():
        (run / relative).write_text(json.dumps(value))
    (run / "artifact_manifest.json").write_text(
        json.dumps(
            {
                "model": "implicit-als-genre-hybrid-v1",
                "config": config,
                "files": {
                    path.relative_to(run).as_posix(): hashlib.sha256(
                        path.read_bytes()
                    ).hexdigest()
                    for path in run.rglob("*")
                    if path.is_file()
                },
            }
        )
    )
    monkeypatch.setenv("MUSIC4ALL_ALS_RUN", str(run))
    return run


def test_als_api_uses_one_run_for_catalog_history_and_rankings(als_run):
    with TestClient(app) as client:
        base = "/api/v1/research"
        info = client.get(f"{base}/info").json()
        assert info["model"] == "implicit-als-genre-hybrid-v1"
        assert info["model_version"].startswith(info["model"] + ":")
        assert client.get(f"{base}/users").json()["items"][0] == {
            "id": "Sample1",
            "history_size": 1,
        }
        history = client.get(f"{base}/users/Sample1/history").json()
        assert [(row["track"]["id"], row["plays"]) for row in history] == [
            ("TrackA", 3)
        ]
        assert client.get(f"{base}/tracks?genre=rock").json()["total"] == 2

        endpoint = f"{base}/recommendations"
        cold = client.post(endpoint, json={"limit": 1}).json()
        assert cold["items"][0]["track_id"] == "TrackA"
        assert cold["items"][0]["reason"] == "popularity"
        genre = client.post(endpoint, json={"genres": ["pop"], "limit": 1}).json()
        assert genre["items"][0]["track_id"] == "TrackC"
        assert genre["items"][0]["reason"] == "content"

        response = client.post(
            endpoint,
            json={"user_id": "Sample1", "recent_track_ids": ["TrackB"], "limit": 2},
        ).json()
        assert response["model_version"] == info["model_version"]
        assert {row["track_id"] for row in response["items"]} == {"TrackC", "TrackD"}
        for row in response["items"]:
            assert row["track"]["display_name"] == f"Track {row['track_id']}"
            assert row["track"]["title"] is None
            assert row["track"]["audio_url"] is None
            assert row["track"]["can_stream"] is False
        assert client.post(endpoint, json={"user_id": "unknown"}).status_code == 404
        assert (
            client.post(endpoint, json={"recent_track_ids": ["tracka"]}).status_code
            == 404
        )
        assert client.post(endpoint, json={"limit": 0}).status_code == 422
        assert client.post(endpoint, json={"genres": ["unknown"]}).status_code == 422


def test_als_api_rejects_mixed_artifact(als_run):
    (als_run / "prepared/item_ids.json").write_text("[]")
    with TestClient(app) as client:
        response = client.get("/api/v1/research/info")
        assert response.status_code == 503
        assert str(als_run) not in response.text
        assert client.get("/health").status_code == 200
