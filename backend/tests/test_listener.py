import json
import wave
from io import BytesIO
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api.routes.listener import ListenerStore, get_listener
from app.main import app


def test_listener_routes_require_authentication():
    response = TestClient(app).get("/api/v1/listener/library")
    assert response.status_code == 401


@pytest.fixture
def listener_client():
    requests = []

    async def override():
        def respond(request):
            requests.append(request)
            return httpx.Response(201)

        async with httpx.AsyncClient(
            base_url="http://test.invalid", transport=httpx.MockTransport(respond)
        ) as client:
            yield ListenerStore(client)

    app.dependency_overrides[get_listener] = override
    try:
        yield TestClient(app), requests
    finally:
        app.dependency_overrides.clear()


def test_event_uses_idempotent_insert_and_server_owned_timestamp(listener_client):
    client, requests = listener_client
    payload = {
        "song_id": str(uuid4()),
        "client_event_id": str(uuid4()),
        "session_id": str(uuid4()),
        "source": "catalog",
        "event_type": "complete",
        "listened_ms": 1234,
    }
    for _ in range(2):
        response = client.post("/api/v1/listener/events", json=payload)
        assert response.status_code == 204
    for request in requests:
        assert request.url.path == "/rest/v1/listening_events"
        assert request.url.params["on_conflict"] == "user_id,client_event_id"
        assert (
            request.headers["prefer"] == "resolution=ignore-duplicates,return=minimal"
        )
        assert json.loads(request.content) == payload
    response = client.post(
        "/api/v1/listener/events", json={**payload, "listened_ms": -1}
    )
    assert response.status_code == 422
    assert len(requests) == 2


def test_demo_preview_has_audio_and_supports_range_requests():
    client = TestClient(app)
    response = client.get("/api/v1/previews/night-bus.wav")
    assert response.headers["content-type"] == "audio/wav"
    with wave.open(BytesIO(response.content)) as stream:
        assert stream.getnframes() / stream.getframerate() == 24
    part = client.get("/api/v1/previews/night-bus.wav", headers={"Range": "bytes=0-3"})
    assert part.status_code == 206 and part.content == b"RIFF"
    assert client.get("/api/v1/previews/unknown.wav").status_code == 404
