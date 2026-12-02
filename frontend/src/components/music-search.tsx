"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { featuredMusic, normalizeMusicQuery, type MusicSearchResponse, type MusicSearchTrack } from "@/lib/music-search";

export default function MusicSearch({ canSearchVideos }: { canSearchVideos: boolean }) {
  const [input, setInput] = useState("");
  const [query, setQuery] = useState("");
  const [tracks, setTracks] = useState(featuredMusic);
  const [selected, setSelected] = useState<MusicSearchTrack | null>(null);
  const [loading, setLoading] = useState(false);
  const [unavailable, setUnavailable] = useState(false);
  const [videoLoading, setVideoLoading] = useState(false);
  const [videoResults, setVideoResults] = useState<MusicSearchTrack[] | null>(null);
  const [videoError, setVideoError] = useState(false);
  const request = useRef<AbortController | null>(null);
  const videoRequest = useRef<AbortController | null>(null);
  const player = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (selected && window.matchMedia("(max-width: 830px)").matches) {
      player.current?.scrollIntoView({ block: "nearest" });
    }
  }, [selected]);

  function select(track: MusicSearchTrack | null) {
    videoRequest.current?.abort();
    setVideoLoading(false);
    setVideoResults(null);
    setVideoError(false);
    setSelected(track);
  }

  async function findVideos(track: MusicSearchTrack) {
    videoRequest.current?.abort();
    const controller = new AbortController();
    videoRequest.current = controller;
    setVideoLoading(true);
    setVideoResults(null);
    setVideoError(false);
    try {
      const params = new URLSearchParams({ q: `${track.title} ${track.artist}`.slice(0, 200) });
      const response = await fetch(`/api/music-videos?${params}`, { signal: controller.signal });
      if (!response.ok) throw new Error("Video search failed");
      const result: { tracks: MusicSearchTrack[] } = await response.json();
      if (!controller.signal.aborted) setVideoResults(result.tracks);
    } catch {
      if (!controller.signal.aborted) setVideoError(true);
    } finally {
      if (!controller.signal.aborted) setVideoLoading(false);
    }
  }

  async function search(text: string) {
    const term = text.trim();
    if (normalizeMusicQuery(term).length < 2) return;
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    setInput(term);
    setQuery(term);
    setLoading(true);
    setUnavailable(false);
    select(null);
    setTracks([]);
    try {
      const response = await fetch(`/api/music-search?${new URLSearchParams({ q: term })}`, { signal: controller.signal });
      if (!response.ok) throw new Error("Search failed");
      const result: MusicSearchResponse = await response.json();
      if (controller.signal.aborted) return;
      setTracks(result.tracks);
      setUnavailable(result.catalogUnavailable);
    } catch {
      if (!controller.signal.aborted) setUnavailable(true);
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void search(input);
  }

  function reset() {
    request.current?.abort();
    setInput("");
    setQuery("");
    setLoading(false);
    setUnavailable(false);
    select(null);
    setTracks(featuredMusic);
  }

  return (
    <section className="discovery-section" id="nghe-nhac" aria-labelledby="music-search-title">
      <div className="discovery-section-title">
        <h2 id="music-search-title">Tìm bài hát và nghệ sĩ</h2>
        <a className="discovery-text-link" href="#thu-vien-mo">Thư viện nhạc mở ↓</a>
      </div>
      <form className="music-search-form" onSubmit={submit}>
        <label className="discovery-sr-only" htmlFor="music-search-input">Tìm bài hát hoặc nghệ sĩ</label>
        <input id="music-search-input" type="search" maxLength={100} placeholder="Ví dụ: Bước Qua Nhau, Mỹ Tâm, Taylor Swift" value={input} onChange={(event) => setInput(event.target.value)} />
        <button className="discovery-primary" type="submit" disabled={normalizeMusicQuery(input).length < 2 || loading}>Tìm nhạc</button>
      </form>
      <div className="music-search-summary">
        <span role="status">
          {loading ? "Đang tìm bài hát…" : query ? `${tracks.length} kết quả cho “${query}”` : "Một số bản phát hành để nghe thử"}
        </span>
        {!!query && <button type="button" onClick={reset}>Xóa tìm kiếm</button>}
      </div>
      {unavailable && <p role="alert">Apple Music đang tạm gián đoạn. Hãy thử lại sau.</p>}
      <div className="music-search-workspace">
        {!!tracks.length && (
          <ol className="music-search-results" aria-label={query ? "Kết quả tìm nhạc" : "Bài hát đề xuất để thử trình phát"}>
            {tracks.map((track) => (
              <li key={track.id}>
                <button type="button" aria-pressed={selected?.id === track.id} aria-label={`${track.source === "YouTube" ? "Mở trình phát" : "Xem bài"} ${track.title} · ${track.artist} · ${track.source}`} onClick={() => select(track)}>
                  <span><strong>{track.title}</strong><small>{track.artist}{track.detail && ` · ${track.detail}`}</small></span>
                  <span>{track.source === "YouTube" ? "Video YouTube" : "Apple Music"}</span>
                </button>
              </li>
            ))}
          </ol>
        )}
        {selected && (
          <div className="open-music-player music-search-player" ref={player}>
            <h3>{selected.title}</h3>
            <p>{selected.artist} · {selected.source}</p>
            {selected.source === "YouTube" && (
              <iframe key={selected.id} className="music-video-embed"
                title={`${selected.title} · YouTube`} src={`https://www.youtube-nocookie.com/embed/${selected.id.slice("youtube-".length)}`}
                referrerPolicy="strict-origin-when-cross-origin"
                allow="encrypted-media; picture-in-picture; fullscreen" allowFullScreen />
            )}
            <div className="open-music-credits">
              <a href={selected.url} target="_blank" rel="noreferrer">Mở trên {selected.source} ↗</a>
              <button type="button" onClick={() => select(null)}>Đóng</button>
            </div>
            {selected.source === "Apple Music" && !canSearchVideos && (
              <p><a href={`https://www.youtube.com/results?${new URLSearchParams({ search_query: `${selected.title} ${selected.artist}` })}`} target="_blank" rel="noreferrer">Tìm video trên YouTube ↗</a></p>
            )}
            {selected.source === "Apple Music" && canSearchVideos && (
              <div className="music-video-search">
                <button type="button" disabled={videoLoading} onClick={() => void findVideos(selected)}>Tìm bản phát trên YouTube</button>
                {videoLoading && <p role="status">Đang tìm video…</p>}
                {videoError && <p role="alert">Chưa tìm được video do YouTube đang tạm gián đoạn.</p>}
                {videoResults?.length === 0 && <p role="status">Chưa có video cho phép nhúng.</p>}
                {!!videoResults?.length && (
                  <ol className="music-search-results" aria-label="Video tìm thấy trên YouTube">
                    {videoResults.map((video) => <li key={video.id}><button type="button" onClick={() => select(video)}><span><strong>{video.title}</strong><small>{video.artist}</small></span></button></li>)}
                  </ol>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </section>
  );
}
