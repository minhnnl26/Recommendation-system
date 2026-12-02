import type { ArtistSummary, Song } from "@/types/catalog";

export function previewSource(song: Song): string | null {
  if (song.status !== "ready" || !song.can_stream || !song.preview_url?.trim()) return null;
  if (song.source_provider === "fma") {
    return /^[a-z0-9][a-z0-9-]{0,63}$/.test(song.external_id) ? `/music/${song.external_id}` : null;
  }

  try {
    const preview = song.preview_url.trim();
    const isDemo = song.source_provider === "demo" && /^\/api\/v1\/previews\/[a-z-]+\.wav$/.test(preview);
    const url = new URL(preview, isDemo ? process.env.NEXT_PUBLIC_API_BASE_URL : undefined);
    return url.protocol === "http:" || url.protocol === "https:" ? url.href : null;
  } catch {
    return null;
  }
}

export function isPlayableSong(song: Song): boolean {
  return previewSource(song) !== null;
}

export function artistsInOrder(artists: ArtistSummary[]): ArtistSummary[] {
  return [...artists].sort(
    (left, right) =>
      (left.artist_order ?? Number.MAX_SAFE_INTEGER) -
      (right.artist_order ?? Number.MAX_SAFE_INTEGER),
  );
}

export function playableQueue(songs: Song[]): Song[] {
  return songs.filter(isPlayableSong);
}

export function adjacentSong(
  queue: Song[],
  currentSongId: string,
  direction: "previous" | "next",
): Song | null {
  const currentIndex = queue.findIndex((song) => song.id === currentSongId);
  if (currentIndex < 0) {
    return null;
  }

  const nextIndex = direction === "next" ? currentIndex + 1 : currentIndex - 1;
  return queue[nextIndex] ?? null;
}

export function formatPlaybackTime(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds < 0) {
    return "0:00";
  }

  const totalSeconds = Math.floor(seconds);
  const minutes = Math.floor(totalSeconds / 60);
  return `${minutes}:${String(totalSeconds % 60).padStart(2, "0")}`;
}
