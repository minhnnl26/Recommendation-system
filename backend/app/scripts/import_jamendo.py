"""Review explicitly selected Jamendo tracks and optionally upsert their metadata."""

import argparse
import asyncio
import json
import re
from datetime import date
from urllib.parse import urlsplit

import httpx

from app.core.config import get_settings
from app.integrations.music_providers.errors import ProviderError
from app.integrations.music_providers.jamendo import JamendoProvider
from app.integrations.music_providers.models import NormalizedTrack

LICENSE_PATH = re.compile(
    r"/(?:licenses/(?:by|by-sa|by-nc|by-nc-sa|by-nd|by-nc-nd)/(?:2\.0|2\.5|3\.0|4\.0)"
    r"|publicdomain/zero/1\.0)/?"
)


def verified_metadata(track: NormalizedTrack) -> dict | None:
    license_url = urlsplit(track.license_url or "")
    audio_url = urlsplit(track.preview_url or "")
    if (
        not track.artist_external_id
        or not track.external_url
        or license_url.hostname != "creativecommons.org"
        or not LICENSE_PATH.fullmatch(license_url.path)
        or audio_url.scheme != "https"
        or audio_url.username
        or audio_url.password
        or not (
            audio_url.hostname == "jamendo.com"
            or (audio_url.hostname or "").endswith(".jamendo.com")
        )
    ):
        return None
    payload = track.model_dump(
        include={
            "external_id",
            "title",
            "artist_external_id",
            "artist_name",
            "album_external_id",
            "album_name",
            "duration_ms",
            "release_date",
            "cover_url",
            "external_url",
            "preview_url",
        }
    )
    payload["license_url"] = (
        f"https://creativecommons.org{license_url.path.rstrip('/')}/"
    )
    try:
        payload["release_date"] = date.fromisoformat(
            track.release_date or ""
        ).isoformat()
    except ValueError:
        payload["release_date"] = None
    return payload


async def run(ids: list[str], apply: bool) -> None:
    settings = get_settings()
    if apply and (not settings.supabase_url or not settings.supabase_secret_key):
        raise SystemExit(
            "Set SUPABASE_URL and SUPABASE_SECRET_KEY to apply the import."
        )
    async with httpx.AsyncClient(timeout=20) as client:
        provider = JamendoProvider(client, settings.jamendo_client_id)
        try:
            tracks = await provider.tracks_by_id(ids)
        except ProviderError as exc:
            raise SystemExit(str(exc)) from exc
        by_id = {track.external_id: verified_metadata(track) for track in tracks}
        for track_id in ids:
            payload = by_id.get(track_id)
            if payload is None:
                print(
                    json.dumps(
                        {"track_id": track_id, "status": "missing_source_metadata"}
                    )
                )
                continue
            if apply:
                key = settings.supabase_secret_key
                try:
                    response = await client.post(
                        f"{settings.supabase_url.rstrip('/')}/rest/v1/rpc/ingest_jamendo_track",
                        headers={"apikey": key, "Authorization": f"Bearer {key}"},
                        json={"p_track": payload},
                    )
                    response.raise_for_status()
                except httpx.HTTPError as exc:
                    raise SystemExit(
                        f"Catalog import failed for track {track_id}"
                    ) from exc
            print(
                json.dumps(
                    {
                        "track_id": track_id,
                        "title": payload["title"],
                        "artist": payload["artist_name"],
                        "license": payload["license_url"],
                        "status": "imported" if apply else "review",
                    },
                    ensure_ascii=False,
                )
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("track_ids", nargs="+")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    ids = list(dict.fromkeys(args.track_ids))
    if len(ids) > 25 or any(not re.fullmatch(r"[0-9]{1,20}", value) for value in ids):
        parser.error("provide at most 25 numeric Jamendo track IDs")
    asyncio.run(run(ids, args.apply))
