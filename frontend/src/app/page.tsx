import Link from "next/link";
import MusicSearch from "@/components/music-search";
import RecommendationExplorer from "@/components/recommendation-explorer";
import graph from "@/lib/recommendation-demo/graph.json";
import "./discovery.css";

const benchmarks = [
  ["item_knn", "Item-kNN"],
  ["hybrid_tags", "Hybrid ALS + tags"],
  ["neumf", "NeuMF (deep learning)"],
  ["als", "ALS"],
  ["bpr", "BPR"],
  ["popularity", "Phổ biến"],
] as const;
const metric = new Intl.NumberFormat("vi-VN", { minimumFractionDigits: 5, maximumFractionDigits: 5 });
const count = new Intl.NumberFormat("vi-VN");

export default function Home() {
  return (
    <div className="discovery-page">
      <header className="discovery-header discovery-container" id="dau-trang">
        <a className="discovery-brand" href="#dau-trang"><span aria-hidden="true">◉</span> Music Recommendation</a>
        <nav aria-label="Điều hướng chính">
          <a href="#goi-y">Thử mô hình</a>
          <a href="#nghe-nhac">Tìm nhạc</a>
          <a href="#danh-gia">Đánh giá</a>
          <Link href="/catalog">Tài khoản</Link>
        </nav>
      </header>
      <main className="discovery-main discovery-container">
        <section className="discovery-hero" aria-labelledby="discovery-title">
          <div className="discovery-hero-copy">
            <p className="discovery-kicker">Đồ án Hệ gợi ý âm nhạc</p>
            <h1 id="discovery-title">Từ bài bạn thích<br />đến bài tiếp theo.</h1>
            <p>Thử Item-kNN trên Music4All-Onion, đổi gu nghe và xem dữ liệu nào đưa một bài vào Top 10.</p>
            <div className="discovery-hero-actions">
              <a className="discovery-primary" href="#goi-y">Thử gợi ý <span aria-hidden="true">↘</span></a>
              {process.env.NEXT_PUBLIC_RESEARCH_ENABLED !== "false" && <Link className="discovery-secondary" href="/research">Tìm bài để gợi ý</Link>}
              <a className="discovery-secondary" href="#nghe-nhac">Tìm nhạc <span aria-hidden="true">↘</span></a>
            </div>
          </div>
        </section>
        <dl className="discovery-stats">
          <div><dt>Lượt nghe trong benchmark</dt><dd>{count.format(graph.sourceEvents)}</dd></div>
          <div><dt>Bài trong catalog nghiên cứu</dt><dd>{count.format(graph.catalogSize)}</dd></div>
          <div><dt>NDCG@10 trên test</dt><dd>{metric.format(graph.benchmarks.item_knn.ndcg)}</dd></div>
        </dl>

        <RecommendationExplorer />
        <MusicSearch />

        <section className="discovery-section discovery-evaluation" id="danh-gia" aria-labelledby="evaluation-title">
          <div className="discovery-section-title">
            <div>
              <p className="discovery-kicker">Kết quả thực nghiệm</p>
              <h2 id="evaluation-title">Item-kNN trên tập test.</h2>
            </div>
            <a className="discovery-text-link" href="https://github.com/minhnnl26/Recommendation-system/blob/feat/music4all-als-demo/docs/experiments/ONION_FOLLOWUP.md">Xem báo cáo và mã nguồn ↗</a>
          </div>
          <div className="discovery-evaluation-grid">
            <div>
              <p>Benchmark giữ toàn bộ lịch sử của {count.format(graph.sampledUsers)} người lấy mẫu từ file nguồn có {count.format(graph.populationEvents)} lượt nghe. Sau khi chia theo thời gian, {count.format(graph.testUsers)} người đủ điều kiện đánh giá test. Item-kNN được chọn trên validation.</p>
              <p className="discovery-cold-result"><strong>Bài chưa có lượt nghe trong train</strong><br />Gợi ý theo thể loại đạt NDCG@10 {metric.format(graph.coldTest.ndcg)}, so với {metric.format(graph.coldTest.randomNdcg)} khi chọn ngẫu nhiên. Phép đo dùng {count.format(graph.coldTest.users)} người trên test.</p>
            </div>
            <table>
              <caption className="discovery-sr-only">Kết quả gợi ý Top 10 trên cùng tập test Music4All-Onion</caption>
              <thead><tr><th scope="col">Phương pháp</th><th scope="col">Recall@10</th><th scope="col">NDCG@10</th></tr></thead>
              <tbody>{benchmarks.map(([key, label]) => (
                <tr key={key}>
                  <th scope="row">{label}</th>
                  <td>{metric.format(graph.benchmarks[key].recall)}</td>
                  <td>{metric.format(graph.benchmarks[key].ndcg)}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        </section>
      </main>
      <footer className="discovery-footer discovery-container">
        <span>Moscati và cộng sự · Music4All-Onion v2 (CC BY 4.0)</span>
        <a href="https://zenodo.org/records/15394646">Dữ liệu nghiên cứu ↗</a>
      </footer>
    </div>
  );
}
