"use client";

import { useMemo, useRef, useState } from "react";
import type { OpenTrack } from "@/lib/open-catalog";
import { suggestPlayable } from "@/lib/recommendation-demo/rank";
import { formatPlaybackTime } from "@/lib/playback";

const mediaSource = (track: OpenTrack) => `/music/${track.id}`;
const PAGE_SIZE = 10;

export default function OpenMusicPlayer({ tracks }: { tracks: OpenTrack[] }) {
  const audioRef = useRef<HTMLAudioElement>(null);
  const [current, setCurrent] = useState(tracks[0]);
  const [playing, setPlaying] = useState(false);
  const [loading, setLoading] = useState(false);
  const [position, setPosition] = useState(0);
  const [error, setError] = useState(false);
  const [query, setQuery] = useState("");
  const [genre, setGenre] = useState("");
  const [page, setPage] = useState(0);
  const [liked, setLiked] = useState<string[]>([]);
  const genres = useMemo(() => {
    const counts = new Map<string, number>();
    for (const track of tracks) {
      for (const tag of track.tags) counts.set(tag, (counts.get(tag) ?? 0) + 1);
    }
    return [...counts].filter(([, count]) => count >= 3).map(([tag]) => tag).sort();
  }, [tracks]);
  const normalizedQuery = query.trim().toLocaleLowerCase();
  const filtered = tracks.filter((track) => (!genre || track.tags.includes(genre)) &&
    [track.title, track.artist, track.album].some((value) => value.toLocaleLowerCase().includes(normalizedQuery)));
  const visible = filtered.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);
  const suggestions = useMemo(() => suggestPlayable(
    tracks,
    liked.length ? tracks.filter((track) => liked.includes(track.id)) : [current],
    current.id,
  ), [tracks, current, liked]);

  function toggleTaste(id: string) {
    setLiked((previous) => previous.includes(id) ? previous.filter((value) => value !== id) : [...previous, id]);
  }

  function play(track: OpenTrack) {
    const audio = audioRef.current;
    if (!audio) return;
    const source = mediaSource(track);
    setError(false);
    if (audio.getAttribute("src") !== source) {
      audio.src = source;
      setCurrent(track);
      setPosition(0);
    } else if (!audio.paused) {
      audio.pause();
      return;
    }
    void audio.play().catch((failure: unknown) => {
      if (audio.getAttribute("src") === source && !(failure instanceof DOMException && failure.name === "AbortError")) {
        setLoading(false);
        setError(true);
      }
    });
  }

  return (
    <section className="discovery-section open-music" id="thu-vien-mo" aria-labelledby="open-music-title">
      <div className="discovery-section-title">
        <div>
          <p className="discovery-kicker">Free Music Archive</p>
          <h2 id="open-music-title">Thư viện nhạc mở</h2>
        </div>
        <p className="discovery-section-description">{tracks.length} bản thu đầy đủ có giọng hát. Chọn bài hợp gu để đổi gợi ý và bấm phát ngay.</p>
      </div>
      <div className="open-music-grid">
        <div className="open-music-list" aria-label="Bản thu có thể phát">
          <div className="open-music-filters">
            <label>Tìm trong thư viện<input type="search" value={query} placeholder="Bài hát, nghệ sĩ hoặc album" onChange={(event) => { setQuery(event.target.value); setPage(0); }} /></label>
            <label>Thể loại<select value={genre} onChange={(event) => { setGenre(event.target.value); setPage(0); }}>
              <option value="">Tất cả</option>
              {genres.map((tag) => <option key={tag}>{tag}</option>)}
            </select></label>
          </div>
          {!filtered.length && <p className="open-music-pager" role="status">Không tìm thấy bài phù hợp.</p>}
          {visible.map((track) => (
            <div key={track.id} className={`open-music-row${current.id === track.id ? " open-music-current" : ""}`}>
              <button type="button" className="open-music-play" aria-label={`${(playing || loading) && current.id === track.id ? "Dừng" : "Phát"} ${track.title}`} onClick={() => play(track)}>
                <span aria-hidden="true">{(playing || loading) && current.id === track.id ? "Ⅱ" : "▶"}</span>
              </button>
              <div className="open-music-track"><strong>{track.title}</strong><span>{track.artist}</span></div>
              <div className="open-music-tags">{track.tags.slice(0, 2).join(" · ")}</div>
              <span className="open-music-time">{track.duration}</span>
              <button type="button" className="open-music-taste" aria-pressed={liked.includes(track.id)} aria-label={`Hợp gu – ${track.title}`} onClick={() => toggleTaste(track.id)}>
                <span aria-hidden="true">{liked.includes(track.id) ? "♥" : "♡"}</span>
              </button>
            </div>
          ))}
          {!!filtered.length && (
            <div className="open-music-pager">
              <span aria-live="polite">{page * PAGE_SIZE + 1}–{page * PAGE_SIZE + visible.length} / {filtered.length} bài</span>
              <button type="button" disabled={!page} onClick={() => setPage(page - 1)}>Trang trước</button>
              <button type="button" disabled={(page + 1) * PAGE_SIZE >= filtered.length} onClick={() => setPage(page + 1)}>Trang sau</button>
            </div>
          )}
        </div>
        <div className="open-music-player">
          <p className="discovery-kicker">{loading ? "Đang tải bản thu" : playing ? "Đang phát" : "Bài đã chọn"}</p>
          <h3>{current.title}</h3>
          <p>{current.artist} · {current.album}</p>
          <audio ref={audioRef} controls preload="none" src={mediaSource(tracks[0])} aria-label="Trình phát bản thu"
            onPlay={() => setLoading(true)}
            onPlaying={() => { setLoading(false); setPlaying(true); }}
            onWaiting={(event) => { if (!event.currentTarget.paused) setLoading(true); }}
            onPause={() => { setLoading(false); setPlaying(false); }}
            onEnded={() => { setLoading(false); setPlaying(false); }}
            onTimeUpdate={(event) => setPosition(event.currentTarget.currentTime)}
            onError={() => { setLoading(false); setPlaying(false); setError(true); }}
          />
          <div className="open-music-credits">
            {(position > 0 || playing) && <span>{formatPlaybackTime(position)} / {current.duration}</span>}
            <a href={current.source}>Nguồn bản thu ↗</a>
            <a href={current.license}>{current.licenseName} ↗</a>
          </div>
          {error && <p role="alert">Trình phát chưa tải được bản thu. Bạn có thể mở bản thu gốc ở trên.</p>}
          <div className="open-music-suggested">
            <h4>Nghe tiếp</h4>
            <div className="open-music-preferences">
              <small aria-live="polite">{liked.length ? `Dựa trên ${liked.length} bài hợp gu` : `Dựa trên ${current.title}`}</small>
              {!!liked.length && <button type="button" onClick={() => setLiked([])}>Xóa lựa chọn</button>}
            </div>
            {!suggestions.length && <p>Chọn thêm bài hợp gu để có gợi ý.</p>}
            {suggestions.map(({ track, tags, sameArtist }) => (
              <button type="button" key={track.id} onClick={() => play(track)}>
                <span><strong>{track.title}</strong><small>{track.artist} · {sameArtist ? "Cùng nghệ sĩ" : tags.slice(0, 3).join(", ")}</small></span>
                <span aria-hidden="true">▶</span>
              </button>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}
