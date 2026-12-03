"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import type { FormEvent } from "react";
import type { Session } from "@supabase/supabase-js";

import { ListenerAccount } from "@/components/listener-account";
import { getArtists, getSong, getSongs } from "@/lib/api";
import { artistsInOrder, formatDuration, formatReleaseDate } from "@/lib/format";
import { listenerRequest, listenerSession, type Library, type Recommendation } from "@/lib/listener";
import type { Artist, Song } from "@/types/catalog";

const PAGE_SIZE = 12;
const emptyLibrary: Library = { liked_song_ids: [], playlists: [] };
const reasons: Record<Recommendation["reason"], string> = {
  session_artist: "Liên quan nghệ sĩ của bài đã chọn",
  liked_artist: "Liên quan nghệ sĩ bạn từng nghe hoặc thích",
  recent_trend: "Được nghe gần đây trên ứng dụng",
  popularity: "Phổ biến trong catalog",
  catalog: "Gợi ý từ catalog",
};

function Cover({ song }: { song: Song }) {
  if (song.cover_url) {
    return (
      <div
        aria-label={`Cover art for ${song.title}`}
        className="song-cover"
        role="img"
        style={{ backgroundImage: `url(${song.cover_url})` }}
      />
    );
  }

  return (
    <div aria-label="Cover art unavailable" className="song-cover cover-placeholder" role="img">
      <span aria-hidden="true">♪</span>
    </div>
  );
}

function SourceLink({ song }: { song: Song }) {
  const url = song.external_url ? URL.parse(song.external_url) : null;
  if (song.source_provider === "demo" || url?.protocol !== "https:") return null;
  const provider = song.source_provider === "fma" ? "Free Music Archive" :
    song.source_provider === "jamendo" ? "Jamendo" : "trang nguồn";
  return <a href={url.href} target="_blank" rel="noopener noreferrer">Mở trên {provider} ↗</a>;
}

function SongCard({ song, children }: { song: Song; children?: React.ReactNode }) {
  const [featuredArtist, ...otherArtists] = artistsInOrder(song.artists);

  return (
    <article className="song-card">
      <Cover song={song} />
      <div className="song-card-body">
        <div className="song-heading">
          <div>
            <p className="song-kicker">{song.source_provider === "demo" ? "Bài mẫu" : song.source_provider}</p>
            <h2>{song.title}</h2>
          </div>
          {song.explicit ? <span className="badge">Explicit</span> : null}
        </div>

        <div className="artist-line" aria-label="Artists">
          {featuredArtist ? <strong>{featuredArtist.name}</strong> : <span>Unknown artist</span>}
          {otherArtists.length > 0 ? (
            <span className="artist-features">
              {otherArtists.map((artist) => artist.name).join(", ")}
            </span>
          ) : null}
        </div>

        <div className="song-meta">
          <span>{song.album?.title ?? "Single"}</span>
          <span>{formatReleaseDate(song.release_date)}</span>
          <span>{formatDuration(song.duration_ms)}</span>
        </div>

        <SourceLink song={song} />
        {children}
      </div>
    </article>
  );
}

export default function CatalogPage() {
  const [songs, setSongs] = useState<Song[]>([]);
  const [searchInput, setSearchInput] = useState("");
  const [activeQuery, setActiveQuery] = useState("");
  const [artistMatches, setArtistMatches] = useState<Artist[]>([]);
  const [selectedArtist, setSelectedArtist] = useState<Artist | null>(null);
  const [offset, setOffset] = useState(0);
  const [hasMore, setHasMore] = useState(true);
  const [isLoading, setIsLoading] = useState(true);
  const [isLoadingMore, setIsLoadingMore] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [seedSong, setSeedSong] = useState<Song | null>(null);
  const [session, setSession] = useState<Session | null>(null);
  const [library, setLibrary] = useState<Library>(emptyLibrary);
  const [libraryError, setLibraryError] = useState("");
  const [libraryBusy, setLibraryBusy] = useState(false);
  const [playlistName, setPlaylistName] = useState("");
  const [activePlaylist, setActivePlaylist] = useState("");
  const [librarySongs, setLibrarySongs] = useState<Song[]>([]);
  const [recommendations, setRecommendations] = useState<Recommendation[]>([]);
  const [recommendationError, setRecommendationError] = useState("");
  const [recommendationLoading, setRecommendationLoading] = useState(false);
  const [revision, setRevision] = useState(0);
  const [eventError, setEventError] = useState("");
  const token = session?.access_token;
  const userId = session?.user.id;
  const sessionUser = useRef<string | undefined>(undefined);
  const searchVersion = useRef(0);

  const loadSongs = useCallback(async (query: string, artistId: string | undefined, nextOffset: number, append: boolean) => {
    const version = ++searchVersion.current;
    if (append) {
      setIsLoadingMore(true);
    } else {
      setIsLoading(true);
    }
    setError(null);

    try {
      const page = await getSongs({
        limit: PAGE_SIZE,
        offset: nextOffset,
        query: artistId ? undefined : query || undefined,
        artistId,
      });
      if (version !== searchVersion.current) return;
      setSongs((current) => (append ? [...current, ...page] : page));
      setOffset(nextOffset + page.length);
      setHasMore(page.length === PAGE_SIZE);
    } catch (requestError) {
      if (version !== searchVersion.current) return;
      setError(requestError instanceof Error ? requestError.message : "Could not load songs");
    } finally {
      if (version === searchVersion.current) {
        setIsLoading(false);
        setIsLoadingMore(false);
      }
    }
  }, []);

  useEffect(() => {
    void loadSongs(activeQuery, selectedArtist?.id, 0, false);
  }, [activeQuery, selectedArtist, loadSongs]);

  useEffect(() => {
    if (!activeQuery) return;
    let current = true;
    void getArtists({ limit: 6, query: activeQuery })
      .then((matches) => { if (current) setArtistMatches(matches); })
      .catch(() => { if (current) setArtistMatches([]); });
    return () => { current = false; };
  }, [activeQuery]);

  useEffect(() => {
    if (!token) return;
    const controller = new AbortController();
    void listenerRequest<Library>(token, "/library", { signal: controller.signal })
      .then((data) => { if (!controller.signal.aborted) setLibrary(data); })
      .catch((err: Error) => { if (!controller.signal.aborted) setLibraryError(err.message); });
    return () => controller.abort();
  }, [token]);

  const playlist = library.playlists.find((item) => item.id === activePlaylist);
  useEffect(() => {
    if (!activePlaylist || !userId) return;
    let current = true;
    const ids = activePlaylist === "likes" ? library.liked_song_ids : playlist?.song_ids ?? [];
    void Promise.allSettled(ids.map(getSong)).then((results) => {
      if (!current) return;
      setLibrarySongs(results.flatMap((result) => result.status === "fulfilled" ? [result.value] : []));
      if (results.some((result) => result.status === "rejected")) {
        setLibraryError("Một số bài trong thư viện hiện không tải được.");
      }
    });
    return () => { current = false; };
  }, [activePlaylist, library.liked_song_ids, playlist, userId]);

  useEffect(() => {
    if (!token || !userId) return;
    const controller = new AbortController();
    const params = new URLSearchParams({ session_id: listenerSession(userId), limit: "6" });
    if (seedSong) params.set("current_song_id", seedSong.id);
    setRecommendationError("");
    setRecommendationLoading(true);
    void listenerRequest<Recommendation[]>(token, `/recommendations?${params}`, { signal: controller.signal })
      .then((result) => { if (!controller.signal.aborted) setRecommendations(result); })
      .catch((err: Error) => { if (!controller.signal.aborted) setRecommendationError(err.message); })
      .finally(() => { if (!controller.signal.aborted) setRecommendationLoading(false); });
    return () => controller.abort();
  }, [seedSong, revision, token, userId]);

  const handleSession = useCallback((next: Session | null) => {
    setSession(next);
    if (sessionUser.current === next?.user.id) return;
    sessionUser.current = next?.user.id;
    setLibrary(emptyLibrary);
    setLibraryBusy(false);
    setActivePlaylist("");
    setLibrarySongs([]);
    setRecommendations([]);
    setSeedSong(null);
    setLibraryError("");
    setEventError("");
  }, []);

  function submitSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const query = searchInput.trim();
    if (query !== activeQuery) setArtistMatches([]);
    setSelectedArtist(null);
    setActiveQuery(query);
  }

  function retry() {
    void loadSongs(activeQuery, selectedArtist?.id, 0, false);
  }

  function recordLike(songId: string) {
    if (!token || !userId) return;
    const body = {
      song_id: songId,
      event_type: "like",
      source: "catalog",
      session_id: listenerSession(userId),
      client_event_id: crypto.randomUUID(),
    };
    const send = () => listenerRequest(token, "/events", { method: "POST", body, keepalive: true });
    void send().catch((err: unknown) => {
      if (err instanceof TypeError || (err instanceof Error && err.message.includes("(503)"))) return send();
      throw err;
    }).catch(() => {
      if (sessionUser.current === userId) setEventError("Một lượt tương tác chưa lưu được.");
    });
  }

  async function changeLibrary(path: string, method: string, body?: object, likedSongId?: string) {
    if (!token || libraryBusy) return;
    setLibraryBusy(true);
    setLibraryError("");
    try {
      await listenerRequest(token, path, { method, body });
      const nextLibrary = await listenerRequest<Library>(token, "/library");
      if (sessionUser.current !== userId) return;
      setLibrary(nextLibrary);
      setRevision((value) => value + 1);
      if (likedSongId && method === "PUT") recordLike(likedSongId);
      if (path === "/playlists") setPlaylistName("");
    } catch (err) {
      if (sessionUser.current === userId) {
        setLibraryError(err instanceof Error ? err.message : "Không thể lưu thay đổi.");
      }
    } finally {
      if (sessionUser.current === userId) setLibraryBusy(false);
    }
  }

  const isEmpty = !isLoading && !error && songs.length === 0;

  return (
    <main className="catalog-page">
      <header className="catalog-header">
        <div>
          <h1>Nhạc của bạn</h1>
          <p className="summary">Đăng nhập để lưu bài, tạo playlist và nhận gợi ý theo bài đã chọn.</p>
        </div>
        <nav className="catalog-demo-links" aria-label="Trải nghiệm demo">
          <Link className="back-link" href="/#goi-y">Thử Item-kNN ↗</Link>
          <Link className="back-link" href="/#nghe-nhac">Tìm nhạc ↗</Link>
        </nav>
      </header>

      <ListenerAccount onSession={handleSession} />
      {token && (
        <section className="state-panel" aria-label="Thư viện">
          <h2>Thư viện</h2>
          <form className="search-form" onSubmit={(event) => {
            event.preventDefault();
            const name = playlistName.trim();
            if (name) void changeLibrary("/playlists", "POST", { name });
          }}>
            <label htmlFor="playlist-name">Tên playlist mới</label>
            <div className="search-controls">
              <input id="playlist-name" required maxLength={100} value={playlistName} onChange={(event) => setPlaylistName(event.target.value)} />
              <button disabled={libraryBusy} type="submit">Tạo playlist</button>
            </div>
          </form>
          <label htmlFor="playlist-select">Mở danh sách</label>
          <select id="playlist-select" value={activePlaylist} onChange={(event) => {
            setLibrarySongs([]);
            setActivePlaylist(event.target.value);
          }}>
            <option value="">Chọn danh sách</option>
            <option value="likes">Yêu thích ({library.liked_song_ids.length})</option>
            {library.playlists.map((list) => <option key={list.id} value={list.id}>{list.name} ({list.song_ids.length})</option>)}
          </select>
          {libraryError && <p role="alert">{libraryError}</p>}
          {playlist && <button type="button" disabled={libraryBusy} onClick={() => {
            if (window.confirm(`Xóa playlist “${playlist.name}”?`)) {
              setActivePlaylist("");
              void changeLibrary(`/playlists/${playlist.id}`, "DELETE");
            }
          }}>Xóa playlist</button>}
          {activePlaylist && <ul>{librarySongs.map((song) => (
            <li key={song.id}>
              {song.title}{" "}
              <SourceLink song={song} />{" "}
              <button type="button" disabled={libraryBusy} onClick={() => void changeLibrary(
                activePlaylist === "likes" ? `/likes/${song.id}` : `/playlists/${activePlaylist}/songs/${song.id}`,
                "DELETE",
              )}>Bỏ khỏi danh sách</button>
            </li>
          ))}</ul>}
        </section>
      )}
      {token && (
        <section className="state-panel" aria-label="Gợi ý cho bạn" aria-busy={recommendationLoading}>
          <h2>Gợi ý cho bạn</h2>
          {seedSong && <p>Bài đầu vào: <strong>{seedSong.title}</strong>{" "}
            <button type="button" onClick={() => setSeedSong(null)}>Bỏ chọn</button>
          </p>}
          {recommendationError && <p role="alert">{recommendationError}{" "}
            <button type="button" onClick={() => setRevision((value) => value + 1)}>Thử lại</button>
          </p>}
          {recommendationLoading && <p role="status">Đang tải gợi ý…</p>}
          {!recommendationLoading && !recommendationError && recommendations.length === 0 && <p>Chưa có bài gợi ý khả dụng.</p>}
          <ul>{recommendations.map(({ song, reason }) => (
            <li key={song.id}>
              <strong>{song.title}</strong>{" "}{reasons[reason]}{" "}<SourceLink song={song} />
            </li>
          ))}</ul>
          {eventError && <p role="status">{eventError}</p>}
        </section>
      )}
      <form className="search-form" onSubmit={submitSearch} role="search">
        <label htmlFor="song-search">Tìm bài hát hoặc nghệ sĩ</label>
        <div className="search-controls">
          <input
            id="song-search"
            onChange={(event) => setSearchInput(event.target.value)}
            placeholder="Tên bài hát hoặc nghệ sĩ"
            type="search"
            value={searchInput}
          />
          <button type="submit">Tìm kiếm</button>
        </div>
        {selectedArtist ? <p>Đang xem bài của <strong>{selectedArtist.name}</strong>{" "}
          <button type="button" onClick={() => setSelectedArtist(null)}>Bỏ lọc</button></p> :
          artistMatches.length > 0 && <div className="search-controls" aria-label="Nghệ sĩ phù hợp">
            {artistMatches.map((artist) => <button key={artist.id} type="button" onClick={() => setSelectedArtist(artist)}>{artist.name}</button>)}
          </div>}
      </form>

      {isLoading ? <p className="state-panel">Loading songs…</p> : null}
      {error ? (
        <div className="state-panel error-panel" role="alert">
          <p>{error}</p>
          <button onClick={retry} type="button">
            Retry
          </button>
        </div>
      ) : null}
      {isEmpty && (selectedArtist || artistMatches.length === 0) ? (
        <div className="state-panel">
          <p>{activeQuery ? `No songs found for “${activeQuery}”.` : "No songs are available yet."}</p>
        </div>
      ) : null}

      {songs.length > 0 ? (
        <>
          <section aria-label="Song catalog" className="song-grid">
            {songs.map((song) => (
              <SongCard key={song.id} song={song}>
                {token && (
                  <>
                    <button type="button" disabled={libraryBusy} onClick={() => void changeLibrary(
                      `/likes/${song.id}`,
                      library.liked_song_ids.includes(song.id) ? "DELETE" : "PUT",
                      undefined,
                      song.id,
                    )}>{library.liked_song_ids.includes(song.id) ? "Bỏ yêu thích" : "Yêu thích"}</button>
                    <button type="button" aria-pressed={seedSong?.id === song.id} onClick={() => setSeedSong(song)}>Dùng làm bài đầu vào</button>
                    {playlist && <button type="button" disabled={libraryBusy || playlist.song_ids.includes(song.id)}
                      onClick={() => void changeLibrary(`/playlists/${playlist.id}/songs/${song.id}`, "PUT")}>
                      Thêm vào {playlist.name}
                    </button>}
                  </>
                )}
              </SongCard>
            ))}
          </section>
          {hasMore ? (
            <div className="load-more-row">
              <button
                disabled={isLoadingMore}
                onClick={() => void loadSongs(activeQuery, selectedArtist?.id, offset, true)}
                type="button"
              >
                {isLoadingMore ? "Loading…" : "Load more"}
              </button>
            </div>
          ) : null}
        </>
      ) : null}
    </main>
  );
}
