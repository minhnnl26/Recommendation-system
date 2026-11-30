from collections.abc import AsyncIterator
from typing import Annotated, Literal
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field, StringConstraints

from app.core.config import get_settings
from app.db.supabase import get_supabase_client
from app.models.catalog import SongResponse
from app.repositories.catalog_repository import CatalogDatabaseError, CatalogRepository

router = APIRouter(prefix="/listener", tags=["listener"])
bearer = HTTPBearer(auto_error=False)


class ListenerStore:
    def __init__(self, client: httpx.AsyncClient):
        self.client = client

    async def request(self, method, resource, *, params=None, body=None, prefer=None):
        try:
            response = await self.client.request(
                method,
                f"/rest/v1/{resource}",
                params=params,
                json=body,
                headers={"Prefer": prefer} if prefer else None,
            )
        except httpx.RequestError as exc:
            raise HTTPException(503, "Listener storage unavailable") from exc
        if response.status_code == 401:
            raise HTTPException(401, "Sign in again")
        if response.status_code in {400, 403, 409}:
            raise HTTPException(422, "The requested action is unavailable")
        if response.is_error:
            raise HTTPException(503, "Listener storage unavailable")
        return response.json() if response.content else None


async def get_listener(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> AsyncIterator[ListenerStore]:
    if credentials is None:
        raise HTTPException(401, "Sign in to continue")
    settings = get_settings()
    if not settings.supabase_url or not settings.supabase_publishable_key:
        raise HTTPException(503, "Listener storage unavailable")
    async with httpx.AsyncClient(
        base_url=settings.supabase_url,
        headers={
            "apikey": settings.supabase_publishable_key,
            "Authorization": f"Bearer {credentials.credentials}",
        },
        timeout=10,
    ) as client:
        try:
            response = await client.get("/auth/v1/user")
        except httpx.RequestError as exc:
            raise HTTPException(503, "Authentication unavailable") from exc
        if response.status_code in {401, 403}:
            raise HTTPException(401, "Sign in again")
        if response.is_error:
            raise HTTPException(503, "Authentication unavailable")
        yield ListenerStore(client)


Store = Annotated[ListenerStore, Depends(get_listener)]


class ProfileInput(BaseModel):
    display_name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)
    ]


class PlaylistInput(BaseModel):
    name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
    ]


Milliseconds = Annotated[int, Field(ge=0, le=86_400_000)]


class ListeningEvent(BaseModel):
    client_event_id: UUID
    session_id: UUID
    song_id: UUID
    event_type: Literal["select", "play", "pause", "seek", "skip", "complete", "like"]
    source: Literal["catalog", "search", "playlist", "recommendation"]
    position_ms: Milliseconds | None = None
    listened_ms: Milliseconds | None = None
    duration_ms: Milliseconds | None = None


class ListenerRecommendation(BaseModel):
    song: SongResponse
    reason: Literal[
        "session_artist", "liked_artist", "recent_trend", "popularity", "catalog"
    ]
    score: float


@router.get("/profile")
async def profile(store: Store):
    rows = await store.request("GET", "profiles", params={"select": "display_name"})
    return {"display_name": rows[0]["display_name"] if rows else ""}


@router.put("/profile")
async def update_profile(body: ProfileInput, store: Store):
    await store.request(
        "POST",
        "profiles",
        params={"on_conflict": "user_id"},
        body={"display_name": body.display_name},
        prefer="resolution=merge-duplicates,return=minimal",
    )
    return body


@router.get("/library")
async def library(store: Store):
    likes = await store.request(
        "GET", "user_likes", params={"select": "song_id", "order": "created_at.desc"}
    )
    playlists = await store.request(
        "GET",
        "playlists",
        params={
            "select": "id,name,playlist_songs(song_id)",
            "order": "created_at.desc,id",
            "playlist_songs.order": "added_at.asc,song_id",
        },
    )
    return {
        "liked_song_ids": [row["song_id"] for row in likes],
        "playlists": [
            {
                "id": row["id"],
                "name": row["name"],
                "song_ids": [item["song_id"] for item in row["playlist_songs"]],
            }
            for row in playlists
        ],
    }


@router.put("/likes/{song_id}", status_code=204)
async def like_song(song_id: UUID, store: Store):
    await store.request(
        "POST",
        "user_likes",
        params={"on_conflict": "user_id,song_id"},
        body={"song_id": str(song_id)},
        prefer="resolution=ignore-duplicates,return=minimal",
    )
    return Response(status_code=204)


@router.delete("/likes/{song_id}", status_code=204)
async def unlike_song(song_id: UUID, store: Store):
    await store.request("DELETE", "user_likes", params={"song_id": f"eq.{song_id}"})
    return Response(status_code=204)


@router.post("/playlists", status_code=201)
async def create_playlist(body: PlaylistInput, store: Store):
    rows = await store.request(
        "POST",
        "playlists",
        params={"select": "id,name"},
        body=body.model_dump(),
        prefer="return=representation",
    )
    return {**rows[0], "song_ids": []}


@router.delete("/playlists/{playlist_id}", status_code=204)
async def delete_playlist(playlist_id: UUID, store: Store):
    await store.request("DELETE", "playlists", params={"id": f"eq.{playlist_id}"})
    return Response(status_code=204)


@router.put("/playlists/{playlist_id}/songs/{song_id}", status_code=204)
async def add_playlist_song(playlist_id: UUID, song_id: UUID, store: Store):
    await store.request(
        "POST",
        "playlist_songs",
        params={"on_conflict": "playlist_id,song_id"},
        body={"playlist_id": str(playlist_id), "song_id": str(song_id)},
        prefer="resolution=ignore-duplicates,return=minimal",
    )
    return Response(status_code=204)


@router.delete("/playlists/{playlist_id}/songs/{song_id}", status_code=204)
async def remove_playlist_song(playlist_id: UUID, song_id: UUID, store: Store):
    await store.request(
        "DELETE",
        "playlist_songs",
        params={"playlist_id": f"eq.{playlist_id}", "song_id": f"eq.{song_id}"},
    )
    return Response(status_code=204)


@router.post("/events", status_code=204)
async def record_event(body: ListeningEvent, store: Store):
    await store.request(
        "POST",
        "listening_events",
        params={"on_conflict": "user_id,client_event_id"},
        body=body.model_dump(mode="json", exclude_none=True),
        prefer="resolution=ignore-duplicates,return=minimal",
    )
    return Response(status_code=204)


@router.get("/recommendations", response_model=list[ListenerRecommendation])
async def recommendations(
    store: Store,
    session_id: UUID,
    current_song_id: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=20)] = 10,
):
    rows = await store.request(
        "POST",
        "rpc/rank_listener_recommendations",
        body={
            "p_session": str(session_id),
            "p_current_song": str(current_song_id) if current_song_id else None,
            "p_limit": limit,
        },
    )
    if not rows:
        return []
    try:
        catalog = CatalogRepository(await get_supabase_client())
        songs = await catalog.list_songs_by_ids([row["song_id"] for row in rows])
    except (CatalogDatabaseError, RuntimeError) as exc:
        raise HTTPException(503, "Catalog database request failed") from exc
    by_id = {row["id"]: row for row in songs}
    return [
        {"song": by_id[row["song_id"]], "reason": row["reason"], "score": row["score"]}
        for row in rows
        if row["song_id"] in by_id
    ]
