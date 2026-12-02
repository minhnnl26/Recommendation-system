import { formatPlaybackTime } from "@/lib/playback";
import starterTracks from "@/lib/recommendation-demo/tracks.json";

export type OpenTrack = {
  id: string;
  title: string;
  artist: string;
  album: string;
  source: string;
  license: string;
  licenseName: string;
  duration: string;
  tags: string[];
};

type CatalogRow = {
  external_id: string;
  title: string;
  artist: string;
  album: string;
  external_url: string;
  license_url: string;
  license_name: string;
  duration_ms: number;
  tags: string[];
};

async function readCatalog<T>(resource: string, params: URLSearchParams): Promise<T> {
  const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const key = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY;
  if (!url || !key) throw new Error("Supabase catalog is not configured");
  const response = await fetch(new URL(`/rest/v1/${resource}?${params}`, url), {
    headers: { apikey: key },
    next: { revalidate: 120 },
    signal: AbortSignal.timeout(5_000),
  });
  if (!response.ok) throw new Error(`Supabase catalog request failed (${response.status})`);
  return response.json() as Promise<T>;
}

export async function listOpenTracks(): Promise<OpenTrack[]> {
  const rows = await readCatalog<CatalogRow[]>("open_music_catalog", new URLSearchParams({
    select: "external_id,title,artist,album,external_url,license_url,license_name,duration_ms,tags",
    order: "artist.asc,title.asc,external_id.asc",
  })).catch(() => []);
  if (!rows.length) {
    return starterTracks.map(({ id, title, artist, album, source, license, duration, tags }) => ({
      id, title, artist, album, source, license, duration, tags,
      licenseName: license.includes("/4.0/") ? "CC BY 4.0" : "CC BY 3.0",
    }));
  }
  return rows.map((row) => ({
    id: row.external_id,
    title: row.title,
    artist: row.artist,
    album: row.album,
    source: row.external_url,
    license: row.license_url,
    licenseName: row.license_name,
    duration: formatPlaybackTime(row.duration_ms / 1000),
    tags: row.tags,
  }));
}

export async function findOpenAudio(id: string): Promise<string | null> {
  if (!/^[a-z0-9][a-z0-9-]{0,63}$/.test(id)) return null;
  const [row] = await readCatalog<{ preview_url: string }[]>("open_music_catalog", new URLSearchParams({
    select: "preview_url",
    external_id: `eq.${id}`,
    limit: "1",
  })).catch(() => []);
  const source = row?.preview_url ?? starterTracks.find((track) => track.id === id)?.audio;
  if (!source) return null;
  const audio = new URL(source);
  if (audio.origin !== "https://files.freemusicarchive.org" || audio.username || audio.password ||
      audio.search || audio.hash || !/^\/storage-freemusicarchive-org\/(?:music|tracks)\//.test(audio.pathname) ||
      !/\.mp3$/i.test(audio.pathname)) return null;
  return audio.href;
}
