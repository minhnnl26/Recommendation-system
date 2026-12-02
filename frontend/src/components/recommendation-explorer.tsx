"use client";

import { useState } from "react";
import graph from "@/lib/recommendation-demo/graph.json";
import { rankExamples, type DemoTrack } from "@/lib/recommendation-demo/rank";

const profiles = Object.entries(graph.styles);
const seedNames = new Map(profiles.flatMap(([style, tracks]) =>
  tracks.map((track, index) => [track.id, `${style} ${index + 1}`] as const),
));
const number = new Intl.NumberFormat("vi-VN");

export default function RecommendationExplorer() {
  const [seeds, setSeeds] = useState<string[]>(graph.styles["Indie Folk"].map(({ id }) => id));
  const [mode, setMode] = useState<"neighbors" | "popular">("neighbors");
  const personalized = mode === "neighbors" && seeds.length > 0;
  const ranked = personalized ? rankExamples(graph.neighbors, seeds) : [];
  const rows: DemoTrack[] = personalized
    ? ranked
    : graph.popular.filter(({ id }) => !seeds.includes(id)).slice(0, 10);

  function toggleSeed(id: string) {
    setSeeds((current) => current.includes(id)
      ? current.filter((item) => item !== id)
      : [...current, id]);
    setMode("neighbors");
  }

  return (
    <section className="discovery-section" id="goi-y" aria-labelledby="model-title">
      <div className="discovery-section-title">
        <div>
          <p className="discovery-kicker">Thử mô hình · Music4All-Onion</p>
          <h2 id="model-title">Một lựa chọn, một Top 10 khác.</h2>
        </div>
        <a className="discovery-text-link" href="#danh-gia">Xem kết quả đánh giá <span aria-hidden="true">↘</span></a>
      </div>
      <div className="discovery-workbench">
        <div className="discovery-inputs">
          <h3>Chọn gu nghe mẫu</h3>
          <p>Chọn nhanh một thể loại hoặc tự kết hợp các bài đầu vào.</p>
          <div className="discovery-presets" aria-label="Gu nghe mẫu">
            {profiles.map(([style, tracks]) => (
              <button type="button" key={style} aria-pressed={seeds.length === tracks.length && tracks.every(({ id }) => seeds.includes(id))} onClick={() => {
                setSeeds(tracks.map(({ id }) => id));
                setMode("neighbors");
              }}>{style}</button>
            ))}
          </div>
          <details>
            <summary>Tùy chỉnh bài đầu vào</summary>
            <div className="discovery-seeds">
              {profiles.flatMap(([, tracks]) => tracks).map((track) => (
                <button key={track.id} type="button" aria-pressed={seeds.includes(track.id)} onClick={() => toggleSeed(track.id)} title={`ID ${track.id}`}>
                  {seedNames.get(track.id)}
                </button>
              ))}
            </div>
          </details>
          <div className="discovery-selection">
            <span>{seeds.length ? seeds.map((id) => seedNames.get(id)).join(" · ") : "Chưa chọn bài"}</span>
            {seeds.length > 0 && <button type="button" onClick={() => setSeeds([])}>Bỏ chọn</button>}
          </div>
        </div>
        <div className="discovery-results">
          <div className="discovery-results-heading">
            <h3>Top {rows.length} đề xuất</h3>
            <div className="discovery-methods" aria-label="Phương pháp gợi ý">
              <button type="button" aria-pressed={mode === "neighbors"} onClick={() => setMode("neighbors")}>Item-kNN</button>
              <button type="button" aria-pressed={mode === "popular"} onClick={() => setMode("popular")}>Phổ biến</button>
            </div>
          </div>
          <p className="discovery-run-status" role="status">{personalized
            ? `Xếp theo tổng độ tương đồng với ${seeds.length} bài đã chọn.`
            : mode === "neighbors" ? "Hãy chọn bài để dùng Item-kNN. Hiện đang hiển thị các bài phổ biến." : "Xếp theo lượt nghe trong tập huấn luyện."}</p>
          <ol className="discovery-ranked">
            {rows.map((track, index) => {
              const scored = ranked[index];
              const evidence = scored?.evidence.slice().sort((a, b) => b.similarity - a.similarity)[0];
              return (
                <li key={track.id}>
                  <span className="discovery-rank" aria-hidden="true">{String(index + 1).padStart(2, "0")}</span>
                  <div className="discovery-track-name">
                    <strong>{track.genres[0] || "Music4All-Onion"}</strong>
                    <small>ID {track.id}</small>
                  </div>
                  {evidence && <div className="discovery-evidence">
                    <span>{seedNames.get(evidence.seed)} · {number.format(evidence.listeners)} người nghe chung</span>
                    {scored.evidence.length > 1 && <small>Khớp với {scored.evidence.length} bài đầu vào</small>}
                  </div>}
                  {scored && <span className="discovery-score" title="Tổng độ tương đồng cosine">{number.format(Math.round(scored.score * 1000) / 1000)}</span>}
                </li>
              );
            })}
          </ol>
          <p className="discovery-note">Dữ liệu công khai chứa ID và thể loại. Bản trình diễn dùng các cặp bài có ít nhất {graph.minimumSharedListeners} người nghe chung trong tập train.</p>
        </div>
      </div>
    </section>
  );
}
