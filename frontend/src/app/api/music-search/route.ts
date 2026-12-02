import { featuredMusic, normalizeMusicQuery, type MusicSearchResponse, type MusicSearchTrack } from "@/lib/music-search";

type AppleRecord = {
  kind?: unknown;
  trackId?: unknown;
  collectionId?: unknown;
  trackName?: unknown;
  artistName?: unknown;
  collectionName?: unknown;
  trackViewUrl?: unknown;
};

function appleTrack(item: AppleRecord | null): MusicSearchTrack | null {
  if (!item || item.kind !== "song" || typeof item.trackName !== "string" || typeof item.artistName !== "string" ||
      typeof item.trackId !== "number" || !Number.isSafeInteger(item.trackId) || item.trackId <= 0 ||
      typeof item.collectionId !== "number" || !Number.isSafeInteger(item.collectionId) || item.collectionId <= 0) return null;
  const albumPath = `/vn/album/album/${item.collectionId}`;
  const canonical = typeof item.trackViewUrl === "string" ? URL.parse(item.trackViewUrl) : null;
  const path = canonical?.origin === "https://music.apple.com" &&
    /^\/vn\/album\/[^/]+\/\d+$/.test(canonical.pathname) &&
    canonical.pathname.endsWith(`/${item.collectionId}`) ? canonical.pathname : albumPath;
  const location = `${path}?i=${item.trackId}`;
  return {
    id: `apple-${item.trackId}`,
    title: item.trackName,
    artist: item.artistName,
    detail: typeof item.collectionName === "string" ? item.collectionName : "",
    source: "Apple Music",
    url: `https://music.apple.com${location}`,
  };
}

async function searchApple(query: string): Promise<MusicSearchTrack[]> {
  const url = new URL("https://itunes.apple.com/search");
  url.search = new URLSearchParams({ term: query, country: "VN", media: "music", entity: "song", limit: "22" }).toString();
  const response = await fetch(url, { next: { revalidate: 300 }, signal: AbortSignal.timeout(6_000), redirect: "error" });
  if (!response.ok) throw new Error("Apple Music search unavailable");
  const data = await response.json() as { results?: AppleRecord[] };
  if (!Array.isArray(data?.results)) throw new Error("Invalid Apple Music results");
  const unique = new Map<string, MusicSearchTrack>();
  for (const item of data.results) {
    const track = appleTrack(item);
    if (!track) continue;
    const key = `${normalizeMusicQuery(track.title)}|${normalizeMusicQuery(track.artist)}`;
    if (!unique.has(key)) unique.set(key, track);
  }
  return [...unique.values()];
}

export async function GET(request: Request) {
  const query = (new URL(request.url).searchParams.get("q") ?? "").normalize("NFC").trim().replace(/\s+/g, " ");
  const normalized = normalizeMusicQuery(query);
  if (normalized.length < 2 || query.length > 100) {
    return Response.json({ error: "Nhập từ 2 đến 100 ký tự để tìm." }, { status: 400 });
  }
  const featured = featuredMusic.filter(({ title, artist }) => {
    const text = normalizeMusicQuery(`${title} ${artist}`);
    return normalized.split(" ").every((word) => text.includes(word));
  });
  try {
    const apple = await searchApple(query);
    return Response.json({ tracks: [...featured, ...apple], catalogUnavailable: false } satisfies MusicSearchResponse);
  } catch {
    return Response.json({ tracks: featured, catalogUnavailable: true } satisfies MusicSearchResponse);
  }
}
