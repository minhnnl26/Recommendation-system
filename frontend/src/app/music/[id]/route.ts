import tracks from "@/lib/recommendation-demo/tracks.json";

export const dynamic = "force-dynamic";

export async function GET(request: Request, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const track = tracks.find((entry) => entry.id === id);
  if (!track) return new Response(null, { status: 404 });

  const range = request.headers.get("range");
  if (range && !/^bytes=(?:\d{1,12}-\d{0,12}|-\d{1,12})$/.test(range)) {
    return new Response(null, { status: 416 });
  }

  try {
    const upstream = await fetch(track.audio, {
      cache: "no-store",
      redirect: "error",
      headers: { "Accept-Encoding": "identity", ...(range ? { Range: range } : {}) },
      signal: AbortSignal.any([request.signal, AbortSignal.timeout(30_000)]),
    });
    if (upstream.status === 416) {
      const contentRange = upstream.headers.get("content-range");
      return new Response(null, { status: 416, headers: contentRange ? { "Content-Range": contentRange } : {} });
    }
    if (!upstream.ok || !upstream.headers.get("content-type")?.startsWith("audio/mpeg")) {
      return new Response(null, { status: 502 });
    }

    const headers = new Headers({
      "Content-Type": "audio/mpeg",
      "X-Content-Type-Options": "nosniff",
      "Cache-Control": "public, max-age=86400",
    });
    for (const key of ["accept-ranges", "content-range"]) {
      const value = upstream.headers.get(key);
      if (value) headers.set(key, value);
    }
    if (upstream.status === 206) {
      if (!/^bytes \d+-\d+\/\d+$/.test(headers.get("content-range") ?? "")) {
        return new Response(null, { status: 502 });
      }
      headers.set("Accept-Ranges", "bytes");
    }
    return new Response(upstream.body, { headers, status: upstream.status });
  } catch {
    return new Response(null, { status: 502 });
  }
}
