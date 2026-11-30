# Kaggle V1: chạy trước để có model và bảng kết quả

Notebook tự chứa code: [`music4all_kaggle_v1_quick.ipynb`](../recommender/notebooks/music4all_kaggle_v1_quick.ipynb). Không cần upload code ZIP, clone GitHub hoặc xin audio trước. Nhu cầu full Music4All vẫn giữ cho giai đoạn sau.

Đã có một lần chạy trên dữ liệu thật ở local: [bảng kết quả V1](experiments/KAGGLE_V1_LOCAL_SMOKE.md), 694 user, Recall@10 test ALS 0,12 và hybrid 0,16 trên 100 user eval. Đây không phải kết quả đã chạy trên Kaggle; giữ đúng nhãn sample khi trình bày.

## Các bước gửi cho bạn training

1. Nhận hai file Onion: `userid_trackid_count.tsv.bz2` và `id_genres_tf-idf.tsv.bz2`. Không gửi `.env`, key, token hoặc mật khẩu. Không cần audio/lyrics/timestamp cho V1.
2. Kaggle → New Notebook → Import Notebook → chọn notebook V1. Có thể tải file notebook từ GitHub bằng Download raw file.
3. Tạo private Dataset chứa hai file còn đuôi `.tsv.bz2`; Add Input vào notebook. Chỉ attach một bản mỗi file để auto-find không chọn nhầm.
4. Bật Internet và dùng CPU. Notebook tạo môi trường riêng với bộ thư viện đã pin. Nếu kernel nằm ngoài Python 3.10–3.12, notebook tải Python 3.11 qua uv.
5. Chạy Run All. Notebook kiểm MD5 của hai file nén theo [Music4All-Onion v2 trên Zenodo](https://zenodo.org/records/15394646), rồi huấn luyện trong môi trường riêng. Kết quả được lưu trong `/kaggle/working`.
6. Khi hoàn tất, xem bảng validation/test của popularity, content, ALS, hybrid; xem 10 bài gợi ý ví dụ. Nếu metric thấp/bằng 0, giữ nguyên kết quả.
7. Tải ZIP từ **Output → /kaggle/working** khi phiên chạy còn mở. Nếu muốn lưu phiên bản, dùng **Quick Save** kèm output files hoặc **Save & Run All** để chạy lại từ đầu.
8. Gửi nhóm `metrics_summary.csv`, `config.json`, `v1_sampling.json`, `prepared/manifest.json`, ảnh bảng kết quả; gửi cả ZIP model/mapping qua Drive/private Dataset cho backend.

## V1 giới hạn gì để chạy nhẹ hơn?

| Tham số | Giá trị mặc định |
|---|---:|
| Dòng đầu count được đọc tối đa | 500.000 |
| User lấy theo thứ tự file tối đa | 1.000 |
| Cặp user–bài giữ tối đa mỗi user | 100 |
| Số cặp tối thiểu để giữ một user | 5 |
| Số chiều ALS | 32 |
| Số vòng ALS | 8 |
| User đánh giá tối đa mỗi split | 100 |
| Top-K | 10 |

Đây là **sample theo prefix/thứ tự file**, không ngẫu nhiên, có thể thiên lệch và **không phải train toàn bộ dataset**. Giữ mọi ID genre trong catalog, nhưng chỉ sample tương tác để fit. Chia hash leave-two-out, chưa có temporal split hoặc xu hướng gần đây. Hai lần chạy cùng input/config cho cùng sample/split; floating-point/thread có thể gây khác biệt số học nhỏ.

Không hứa thời gian cụ thể trên Kaggle khi chưa đo runtime đó. V1 giảm khối lượng fit/eval và không scan toàn bộ 50 triệu dòng; lần cài thư viện/upload input vẫn có thể mất thời gian. Sau khi có baseline, tăng sample hoặc chuyển notebook đầy đủ, không sửa số liệu hay gọi V1 là full.

## Kết quả cần có

- `model/als.npz`: model.
- `prepared/`: mapping ID, genre và ma trận train/validation/test.
- `metrics.json`, `metrics_summary.csv`: metric/time của các phương pháp.
- `v1_sampling.json`, `config.json`: mẫu và cấu hình thực tế.
- `artifact_manifest.json`: hashes các artifact training.
- Notebook hiển thị 10 gợi ý ví dụ sau khi nạp lại artifact.

### Dùng ZIP trên `/research`

Giải nén ZIP vào `artifacts/`. Từ root repo, trỏ đến thư mục chứa `artifact_manifest.json` rồi chạy backend và frontend:

```bash
uv sync --project backend --locked --group als --python 3.11
MUSIC4ALL_ALS_RUN="$PWD/artifacts/music4all-v1-<run-id>" OPENBLAS_NUM_THREADS=1 \
  uv run --project backend --locked --group als --python 3.11 \
  python -m uvicorn app.research_demo:app --app-dir backend --host 127.0.0.1 --port 8001
```

Trong terminal khác, chạy `npm --prefix frontend ci` và `npm --prefix frontend run dev`, rồi mở `http://localhost:3000/research`. Backend kiểm hash các file cần cho inference và nạp model một lần khi khởi động. Khi không cấu hình `MUSIC4ALL_ALS_RUN`, app dùng artifact SQLite theo [hướng dẫn Item-kNN](MUSIC4ALL_LOCAL_DEMO.md). Nếu đã cấu hình ALS mà artifact bị thiếu hoặc sai, route research trả 503.

`GET /api/v1/research/info` trả tên, phiên bản mô hình và quy mô train. `POST /api/v1/research/recommendations` nhận `user_id` tùy chọn, `genres` (tối đa 10), `recent_track_ids` (tối đa 5, mới nhất đứng trước) và `limit` (1–50). Bỏ `user_id` để chạy cold start. ID dạng chuỗi phân biệt hoa thường; API trả 404 với user hoặc recent track lạ, 422 với genre hoặc tham số sai. Kết quả gồm gợi ý Top-N, điểm thành phần, lý do theo thành phần đóng góp lớn nhất và phiên bản model. Với Onion, tên hiển thị là `Track <ID>`, metadata và URL audio là `null`. Luồng này dùng cho demo local cùng hồ sơ nghe mẫu.

## Sau run V1

- **Người tổng hợp báo cáo:** ghi đúng sample/hash split, số user/item/pairs, so sánh metric; dùng validation để chọn cấu hình, giữ test cho báo cáo cuối.
- **Data:** xin Music4All gốc, bổ sung metadata/audio 30 giây sau; tải timestamp khi làm đánh giá theo thời gian.

**Commit:** source/config/tests, notebook xóa output và báo cáo metric tổng hợp nhỏ đã review. **Không commit:** raw data, model/CSR, ZIP, `.env`, token, notebook output chứa lịch sử/đường dẫn riêng. Chia sẻ artifact qua kho riêng. Checklist chi tiết ở [TEAM_NEXT_STEPS.md](TEAM_NEXT_STEPS.md).

## Chạy cùng V1 ở máy local

```bash
uv sync --project recommender/training --dev --locked
uv run --project recommender/training python recommender/training/quick_v1.py \
  --onion-root data/raw/music4all-onion \
  --output artifacts/music4all-v1-run-001 \
  --scratch /tmp/music4all-v1-run-001
```

Output và scratch phải là đường dẫn mới. Script không ghi đè run cũ. Notebook tự đặt run ID theo thời gian để tránh lỗi này.
