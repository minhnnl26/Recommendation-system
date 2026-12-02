import type { MusicSearchTrack } from "@/lib/music-search";

type VideoResult = {
  id?: { videoId?: string };
  snippet?: { title?: string; channelTitle?: string };
};

export async function GET(request: Request) {
  const key = process.env.YOUTUBE_DATA_API_KEY?.trim();
  if (!key) return Response.json({ error: "Chưa cấu hình YouTube Data API." }, { status: 503 });
  const query = (new URL(request.url).searchParams.get("q") ?? "").normalize("NFC").trim().replace(/\s+/g, " ");
  if (query.length < 2 || query.length > 200) return Response.json({ error: "Từ khóa không hợp lệ." }, { status: 400 });

  const url = new URL("https://www.googleapis.com/youtube/v3/search");
  url.search = new URLSearchParams({
    key,
    q: query,
    part: "snippet",
    fields: "items(id(videoId),snippet(title,channelTitle))",
    type: "video",
    regionCode: "VN",
    videoCategoryId: "10",
    videoEmbeddable: "true",
    videoSyndicated: "true",
    maxResults: "5",
  }).toString();

  try {
    const response = await fetch(url, { next: { revalidate: 21600 }, signal: AbortSignal.timeout(6_000), redirect: "error" });
    if (!response.ok) throw new Error("YouTube search failed");
    const body = await response.json() as { items?: VideoResult[] };
    if (!Array.isArray(body?.items)) throw new Error("Invalid YouTube search output");
    const tracks: MusicSearchTrack[] = [];
    for (const item of body.items) {
      const id = item?.id?.videoId;
      const title = item?.snippet?.title;
      const channel = item?.snippet?.channelTitle;
      if (!id || !/^[a-zA-Z0-9_-]{11}$/.test(id) || !title || !channel) continue;
      tracks.push({
        id: `youtube-${id}`,
        title,
        artist: channel,
        detail: "",
        source: "YouTube",
        url: `https://www.youtube.com/watch?v=${id}`,
      });
    }
    return Response.json({ tracks });
  } catch {
    return Response.json({ error: "Tìm video YouTube đang tạm gián đoạn." }, { status: 502 });
  }
}
