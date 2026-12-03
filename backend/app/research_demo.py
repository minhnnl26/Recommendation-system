"""Run with uvicorn app.research_demo:app. Independent of Supabase and .env."""

import logging
import os
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal
from zipfile import BadZipFile

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from app.api.health import router as health_router
from app.repositories.als_research_repository import AlsResearchStore
from app.repositories.item_knn_research_repository import ItemKnnResearchStore
from app.repositories.research_repository import DEFAULT_ARTIFACT, ResearchStore

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    run = os.environ.get("MUSIC4ALL_ALS_RUN")
    report = os.environ.get("MUSIC4ALL_ITEM_KNN_REPORT")
    catalog = os.environ.get("MUSIC4ALL_ITEM_KNN_CATALOG")
    metadata_root = os.environ.get("MUSIC4ALL_TRACK_METADATA")
    try:
        if report:
            app.state.research_store = await run_in_threadpool(
                ItemKnnResearchStore,
                Path(report),
                Path(metadata_root) if metadata_root else None,
            )
        elif catalog:
            app.state.research_store = await run_in_threadpool(
                ItemKnnResearchStore,
                Path(catalog),
                Path(metadata_root) if metadata_root else None,
                catalog_only=True,
            )
        elif run:
            app.state.research_store = await run_in_threadpool(
                AlsResearchStore, Path(run)
            )
        else:
            path = Path(os.environ.get("MUSIC4ALL_ARTIFACT", str(DEFAULT_ARTIFACT)))
            app.state.research_store = await run_in_threadpool(ResearchStore, path)
    except (
        OSError,
        ValueError,
        sqlite3.Error,
        KeyError,
        TypeError,
        ImportError,
        AttributeError,
        EOFError,
        BadZipFile,
    ):
        logger.warning("Unable to load Music4All research artifact", exc_info=True)
        app.state.research_store = None
    yield


app = FastAPI(title="Music4All local research demo", lifespan=lifespan)
frontend_origins = ["http://localhost:3000", "http://127.0.0.1:3000"]
frontend_origin = os.environ.get("MUSIC4ALL_RESEARCH_FRONTEND_ORIGIN")
if frontend_origin:
    frontend_origins.append(frontend_origin)
app.add_middleware(
    CORSMiddleware,
    allow_origins=frontend_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)
app.include_router(health_router)


def get_store(
    request: Request,
) -> ResearchStore | AlsResearchStore | ItemKnnResearchStore:
    store = getattr(request.app.state, "research_store", None)
    if store is None:
        raise HTTPException(503, "Music4All research artifact unavailable")
    return store


Store = Annotated[
    ResearchStore | AlsResearchStore | ItemKnnResearchStore, Depends(get_store)
]


@app.get("/api/v1/research/info")
def info(store: Store):
    return {
        **store.metadata,
        "genres": store.genres,
        "model": store.model,
        "model_version": store.model_version,
    }


@app.get("/api/v1/research/tracks")
def tracks(
    store: Store,
    query: Annotated[str, Query(max_length=120)] = "",
    genre: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    query = query.strip().casefold()
    hits = []
    for item, track in store.tracks.items():
        if genre is not None and genre not in track["features"]:
            continue
        relevance = 0
        if query:
            title = (track.get("title") or "").casefold()
            artist = (track.get("artist") or "").casefold()
            if query in (item.casefold(), title, artist):
                relevance = 3
            elif title.startswith(query) or artist.startswith(query):
                relevance = 2
            elif (
                query in f"{title} {artist}"
                or query in f"{artist} {title}"
                or query in item.casefold()
                or query in (track.get("album") or "").casefold()
                or any(query in tag.casefold() for tag in track["tags"])
                or any(query in g.casefold() for g in track["features"])
            ):
                relevance = 1
            else:
                continue
        hits.append((-relevance, -track["plays"], item))
    hits.sort()
    return {
        "total": len(hits),
        "items": [
            store.public_track(item) for _, _, item in hits[offset : offset + limit]
        ],
    }


@app.get("/api/v1/research/tracks/{track_id}")
def detail(track_id: str, store: Store):
    if track_id not in store.tracks:
        raise HTTPException(404, "Track not found")
    return store.public_track(track_id)


@app.get("/api/v1/research/users")
def users(
    store: Store,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    return {
        "total": len(store.user_ids),
        "items": [
            {"id": user, "history_size": store.history_size(user)}
            for user in store.user_ids[offset : offset + limit]
        ],
    }


@app.get("/api/v1/research/users/{user_id}/history")
def history(user_id: str, store: Store):
    user_history = store.history(user_id)
    if user_history is None:
        raise HTTPException(404, "Research user not found")
    return [
        {"track": store.public_track(item), "plays": plays}
        for item, plays in sorted(
            user_history.items(), key=lambda pair: (-pair[1], pair[0])
        )
    ]


class RecommendationRequest(BaseModel):
    user_id: str | None = None
    genres: list[str] = Field(default_factory=list, max_length=10)
    recent_track_ids: list[str] = Field(default_factory=list, max_length=5)
    cold_only: bool = False
    limit: int = Field(default=10, ge=1, le=50)


class GenreWeight(BaseModel):
    name: str
    weight: float


class ResearchTrack(BaseModel):
    id: str
    display_name: str
    title: str | None
    artist: str | None
    album: str | None
    genres: list[GenreWeight]
    tags: list[str]
    training_plays: int
    audio_url: str | None
    can_stream: bool


class RecommendationScores(BaseModel):
    collaborative: float
    content: float
    popularity: float


class RecommendationEvidence(BaseModel):
    track_id: str
    title: str
    contribution: float


class Recommendation(BaseModel):
    track_id: str
    track: ResearchTrack
    score: float
    components: RecommendationScores
    reason: Literal["collaborative", "content", "popularity"]
    evidence: list[RecommendationEvidence] = Field(default_factory=list)


class RecommendationResponse(BaseModel):
    model: str
    model_version: str
    items: list[Recommendation]


@app.post("/api/v1/research/recommendations", response_model=RecommendationResponse)
def recommendations(body: RecommendationRequest, store: Store):
    if body.user_id is not None and body.user_id not in store.user_ids:
        raise HTTPException(404, "Research user not found")
    if any(item not in store.tracks for item in body.recent_track_ids):
        raise HTTPException(404, "Recent track not found")
    if any(genre not in store.genres for genre in body.genres):
        raise HTTPException(422, "Unknown genre")
    if body.cold_only and (
        not isinstance(store, ItemKnnResearchStore) or not store.cold_method
    ):
        raise HTTPException(422, "Cold-item scoring is unavailable for this model")
    scoring = (
        {"cold_only": body.cold_only} if isinstance(store, ItemKnnResearchStore) else {}
    )
    rows = store.rank(
        body.user_id,
        list(dict.fromkeys(body.genres)),
        list(dict.fromkeys(body.recent_track_ids)),
        body.limit,
        **scoring,
    )
    return {
        "model": store.model,
        "model_version": store.model_version,
        "items": [
            {**row, "track": store.public_track(row["track_id"])} for row in rows
        ],
    }
