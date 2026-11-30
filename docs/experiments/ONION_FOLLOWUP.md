# Thí nghiệm mở rộng trên Music4All-Onion

Chạy local ngày 2026-11-30 sau [baseline Kaggle V1](KAGGLE_V1_RUN.md). Dữ liệu từ [Music4All-Onion v2](https://zenodo.org/records/15394646).

## Chọn cấu hình bằng validation

Trên ma trận train của V1, so sánh 30 cấu hình gồm ba mức factors (16, 32, 64), hai mức regularization (0,05, 0,10) và năm bộ trọng số ALS/genre/popularity. Đánh giá cả 694 user có validation. Tiêu chí chọn là NDCG@10, dùng Recall@10 nếu bằng điểm. Script `tune_validation.py` chỉ đọc train và validation.

| Cấu hình | Factors | Regularization | Trọng số ALS/genre/popularity | Recall@10 | NDCG@10 |
|---|---:|---:|---|---:|---:|
| V1 | 32 | 0,05 | 0,50 / 0,40 / 0,10 | 0,13545 | 0,06760 |
| Được chọn | 64 | 0,05 | 0,70 / 0,20 / 0,10 | 0,17435 | 0,09601 |

Kết quả này dùng để chọn cấu hình trên mẫu V1. Demo `/research` tiếp tục dùng ZIP Kaggle V1 để tái lập kết quả đã bàn giao.

## Đánh giá theo thời gian

Chạy riêng với cấu hình đã chọn, đọc 1.000.000 sự kiện đầu từ file timestamp khớp MD5 Zenodo. Giữ catalog 109.269 track và 1.103 user có train, gồm 255.490 cặp train, 23.331 cặp validation và 20.407 cặp test. Cutoff UTC của validation là 2013-08-21 18:36:45 và của test là 2013-12-05 06:54:15. Đánh giá 500 user mỗi split. Một user có thể có nhiều bài giữ riêng.

| Split | Phương pháp | Recall@10 | NDCG@10 |
|---|---|---:|---:|
| Validation | Popularity | 0,00352 | 0,01395 |
| Validation | Content | 0,00129 | 0,00448 |
| Validation | ALS | 0,01420 | 0,04641 |
| Validation | Hybrid | 0,01647 | 0,05153 |
| Test | Popularity | 0,00729 | 0,01675 |
| Test | Content | 0,00173 | 0,00388 |
| Test | ALS | 0,01488 | 0,04532 |
| Test | Hybrid | 0,01471 | 0,04506 |

ALS và hybrid cho kết quả gần nhau trên temporal test. Đây là mẫu theo thứ tự file và dùng giao thức đánh giá khác V1, nên báo riêng. Các mốc 2013 thuộc lịch sử benchmark. Xu hướng trong catalog của website được tính từ tương tác trong bảy ngày gần nhất.

Từ root repo, chạy hai lệnh sau với file timestamp và genre trong `data/raw/music4all-onion/`. Chọn thư mục output mới nếu đã chạy một lần.

```bash
uv run --project recommender/training python recommender/training/prepare.py --config recommender/training/configs/temporal_sample.json
uv run --project recommender/training python recommender/training/train.py --config recommender/training/configs/temporal_sample.json
```

## So sánh đặc trưng nội dung

Giữ mô hình ALS và trọng số hybrid đã có, rồi thay đặc trưng dùng để tính độ tương đồng nội dung. Cả ba lượt dùng cùng 500 user validation của mẫu temporal. Tags dùng trọng số gốc từ `id_tags_dict.tsv.bz2`, tính IDF trên catalog và chuẩn hóa L2. Musicnn dùng 50 giá trị mỗi bài và cũng chuẩn hóa L2. Hai file nguồn khớp MD5 Zenodo.

| Đặc trưng | Số bài có đặc trưng | Content Recall@10 | Content NDCG@10 | Hybrid Recall@10 | Hybrid NDCG@10 |
|---|---:|---:|---:|---:|---:|
| Genre | 109.242 | 0,00129 | 0,00448 | 0,01647 | 0,05153 |
| Tags | 88.092 | 0,00413 | 0,01433 | 0,01639 | 0,05357 |
| Musicnn | 109.268 | 0,00034 | 0,00081 | 0,01382 | 0,04611 |

Tags đạt NDCG@10 cao nhất trong phép so sánh validation này. Điểm chưa được đo trên test cho hai bộ đặc trưng bổ sung. Web demo tiếp tục dùng model Kaggle V1.

```bash
uv run --project recommender/training python recommender/training/compare_content.py \
  artifacts/music4all-temporal-sample \
  data/raw/music4all-onion/id_tags_dict.tsv.bz2 \
  data/raw/music4all-onion/id_musicnn.tsv.bz2
```

## Thử phân loại thể loại bằng đặc trưng audio

Huấn luyện One-vs-Rest SGD logistic từ 50 đặc trưng musicnn theo track. Train/validation/test có 87.392 / 10.924 / 10.925 bài. Giữ 335 nhãn đủ hỗ trợ, chọn threshold 0,35 trên validation. Test micro-F1 đạt 0,04112 và macro-F1 đạt 0,03159. Hai điểm thấp cho thấy mô hình thử nghiệm này chưa phù hợp để tự gán thể loại trong ứng dụng. Cách chia hiện tại tách theo track và có thể trùng nghệ sĩ giữa các split.

Chi tiết đầu ra, ma trận và mô hình nằm trong `artifacts/`.
