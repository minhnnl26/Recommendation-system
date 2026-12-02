"use client";

import { useRef, useState } from "react";
import tracks from "@/lib/recommendation-demo/tracks.json";
import { suggestPlayable } from "@/lib/recommendation-demo/rank";
import { formatPlaybackTime } from "@/lib/playback";

type Track = (typeof tracks)[number];
const mediaSource = (track: Track) => `/music/${track.id}`;

export default function OpenMusicPlayer() {
  const audioRef = useRef<HTMLAudioElement>(null);
  const [current, setCurrent] = useState<Track>(tracks[0]);
  const [playing, setPlaying] = useState(false);
  const [loading, setLoading] = useState(false);
  const [position, setPosition] = useState(0);
  const [error, setError] = useState(false);
  const suggestions = suggestPlayable(tracks, current);

  function play(track: Track) {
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
    <section className="discovery-section open-music" id="nghe-nhac" aria-labelledby="open-music-title">
      <div className="discovery-section-title">
        <div>
          <p className="discovery-kicker">Free Music Archive</p>
          <h2 id="open-music-title">Nghe nhạc có giọng hát.</h2>
        </div>
        <p className="discovery-section-description">Tám bản thu đầy đủ. Mục Nghe tiếp dùng nghệ sĩ và thể loại chung trong catalog này.</p>
      </div>
      <div className="open-music-grid">
        <div className="open-music-list" aria-label="Bản thu có thể phát">
          {tracks.map((track) => (
            <div key={track.id} className={`open-music-row${current.id === track.id ? " open-music-current" : ""}`}>
              <button type="button" className="open-music-play" aria-label={`${(playing || loading) && current.id === track.id ? "Dừng" : "Phát"} ${track.title}`} onClick={() => play(track)}>
                <span aria-hidden="true">{(playing || loading) && current.id === track.id ? "Ⅱ" : "▶"}</span>
              </button>
              <div className="open-music-track"><strong>{track.title}</strong><span>{track.artist}</span></div>
              <div className="open-music-tags">{track.tags.slice(0, 2).join(" · ")}</div>
              <span className="open-music-time">{track.duration}</span>
              <a className="open-music-source" href={track.source} aria-label={`Nguồn của ${track.title}`}>Nguồn ↗</a>
            </div>
          ))}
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
            <a href={current.source}>Bản thu gốc ↗</a>
            <a href={current.license}>{current.license.includes("/4.0/") ? "CC BY 4.0" : "CC BY 3.0"} ↗</a>
          </div>
          {error && <p role="alert">Trình phát chưa tải được bản thu. Bạn có thể mở bản thu gốc ở trên.</p>}
          <div className="open-music-suggested">
            <h4>Nghe tiếp</h4>
            {suggestions.map(({ track, tags, sameArtist }) => (
              <button type="button" key={track.id} onClick={() => play(track)}>
                <span><strong>{track.title}</strong><small>{sameArtist ? `Cùng nghệ sĩ · ${track.artist}` : `Chung thể loại · ${tags.join(", ")}`}</small></span>
                <span aria-hidden="true">▶</span>
              </button>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}
