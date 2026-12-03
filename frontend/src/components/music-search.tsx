"use client";

import { useRef, useState, type FormEvent } from "react";
import { normalizeMusicQuery, type MusicSearchResponse, type MusicSearchTrack } from "@/lib/music-search";

export default function MusicSearch() {
  const [input, setInput] = useState("");
  const [query, setQuery] = useState("");
  const [tracks, setTracks] = useState<MusicSearchTrack[]>([]);
  const [loading, setLoading] = useState(false);
  const [unavailable, setUnavailable] = useState(false);
  const request = useRef<AbortController | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const term = input.trim();
    if (normalizeMusicQuery(term).length < 2) return;
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    setQuery(term);
    setLoading(true);
    setUnavailable(false);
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

  function reset() {
    request.current?.abort();
    setInput("");
    setQuery("");
    setLoading(false);
    setUnavailable(false);
    setTracks([]);
  }

  return (
    <section className="discovery-section" id="nghe-nhac" aria-labelledby="music-search-title">
      <div className="discovery-section-title">
        <h2 id="music-search-title">Tìm bài hát và nghệ sĩ</h2>
        <p className="discovery-section-description">Mở kết quả trên Apple Music hoặc YouTube.</p>
      </div>
      <form className="music-search-form" onSubmit={submit}>
        <label className="discovery-sr-only" htmlFor="music-search-input">Tìm bài hát hoặc nghệ sĩ</label>
        <input id="music-search-input" type="search" maxLength={100} placeholder="Ví dụ: Bước Qua Nhau, Mỹ Tâm, Taylor Swift" value={input} onChange={(event) => setInput(event.target.value)} />
        <button type="submit" disabled={normalizeMusicQuery(input).length < 2 || loading}>Tìm nhạc</button>
      </form>
      {query && (
        <div className="music-search-summary">
          <span role="status">
            {loading ? "Đang tìm bài hát…" : unavailable && !tracks.length ? "Tìm kiếm đang tạm gián đoạn." : `${tracks.length} kết quả cho “${query}”`}
          </span>
          <button type="button" onClick={reset}>Xóa tìm kiếm</button>
        </div>
      )}
      {!!tracks.length && (
        <ol className="music-search-results" aria-label="Kết quả tìm nhạc">
          {tracks.map((track) => (
            <li key={track.id}>
              <a href={track.url} target="_blank" rel="noopener noreferrer" aria-label={`${track.title} · ${track.artist} · Mở trên ${track.source}`}>
                <span><strong>{track.title}</strong><small>{track.artist}{track.detail && ` · ${track.detail}`}</small></span>
                <span>Mở trên {track.source} ↗</span>
              </a>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
