# Kết quả Music4All-Onion V1 trên Kaggle

Run `music4all-v1-20261130-054733-267881`, ngày 2026-11-30. Notebook Kaggle chạy trên CPU, tải hai file nén từ [Music4All-Onion v2 trên Zenodo](https://zenodo.org/records/15394646) và kiểm MD5 trước khi huấn luyện.

## Dữ liệu và cấu hình

- Đọc 500.000 dòng đầu file count. Giữ 694 user và 62.609 cặp tương tác theo thứ tự xuất hiện trong file, tối đa 100 cặp mỗi user.
- Chia theo hash leave-two-out với seed 42. Tập train có 61.221 cặp, validation và test mỗi tập có 694 cặp. Mỗi split đánh giá 100 user và mỗi user có một bài giữ riêng.
- Catalog có 109.269 ID bài. ALS dùng 32 factors, 8 vòng lặp, regularization 0,05 và confidence alpha 20.
- Hybrid dùng trọng số ALS 0,5, nội dung 0,4 và độ phổ biến 0,1.

## Kết quả

| Split | Phương pháp | Recall@10 | NDCG@10 | MRR@10 | Precision@10 |
|---|---|---:|---:|---:|---:|
| Validation | Popularity | 0,000 | 0,00000 | 0,00000 | 0,000 |
| Validation | Content | 0,010 | 0,00315 | 0,00125 | 0,001 |
| Validation | ALS | 0,140 | 0,06360 | 0,04070 | 0,014 |
| Validation | Hybrid | 0,130 | 0,07046 | 0,05186 | 0,013 |
| Test | Popularity | 0,010 | 0,01000 | 0,01000 | 0,001 |
| Test | Content | 0,000 | 0,00000 | 0,00000 | 0,000 |
| Test | ALS | 0,120 | 0,06934 | 0,05354 | 0,012 |
| Test | Hybrid | 0,160 | 0,10073 | 0,08208 | 0,016 |

Fit ALS mất 0,506 giây. Đánh giá mất 0,884 giây trên validation và 0,896 giây trên test. Các mốc này chỉ đo fit và đánh giá.

Hybrid tìm lại bài giữ riêng cho 16/100 user trên test. Trên validation, ALS có Recall@10 cao hơn và hybrid có NDCG@10 cao hơn. Cần chọn trước metric chính rồi dùng validation để điều chỉnh trọng số. Kết quả áp dụng cho mẫu V1 chia theo hash và chịu ảnh hưởng của thứ tự dữ liệu nguồn.

## Bàn giao mô hình

- ZIP nằm trong `artifacts/` và được lưu ngoài Git. SHA-256 là `d5a1652cd36ce8e20e1bdd6be94283a9a0ce85f30ba9a0baaae2e921ff8bbdc9`.
- Đã kiểm SHA-256 của 15 file theo manifest. FastAPI nạp trực tiếp artifact Kaggle với phiên bản `implicit-als-genre-hybrid-v1:657f59e66e390fa9`. Đã kiểm thử cold start và Top-10 cho hồ sơ mẫu có genre và recent track. Kết quả loại bài trong lịch sử và ngữ cảnh, với URL audio `null`.
