# Thí nghiệm mở rộng trên Music4All-Onion

Phần dưới ghi kết quả của các thử nghiệm ban đầu. Xem [thí nghiệm hợp nhất ứng viên và LambdaRank](HYBRID_RANKING.md) để đối chiếu các mô hình trên cùng lịch sử cập nhật.

Xem [thí nghiệm xếp lại ứng viên Item-kNN](ITEM_KNN_RERANK.md) để đối chiếu kết quả khi giữ nguyên lịch sử, cập nhật lịch sử và kiểm tra trên nhóm người nghe khác.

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

## Benchmark chính trên 5 triệu lượt nghe

Chạy ngày 2026-12-02 trên 5.000.000 lượt nghe đầu file timestamp của Music4All-Onion v2. Mẫu giữ 4.250 người dùng có train và 109.269 bài trong catalog. Sau khi gộp theo cặp user–bài hát, có 1.186.998 cặp train, 103.511 cặp validation và 88.710 cặp test. Cắt toàn cục theo thời gian tại 2013-08-18 04:25:38 UTC và 2013-12-01 22:28:02 UTC. Lấy 1.000 người dùng đủ điều kiện mỗi tập bằng seed 42 và dùng cùng nhóm người dùng cho mọi phương pháp. Khi tính điểm, mô hình chỉ dùng train. Khi xếp hạng test, loại các bài người dùng đã nghe trong train hoặc validation.

| Phương pháp | Validation NDCG@10 | Test Recall@10 | Test NDCG@10 | Test MRR@10 | Test Precision@10 | Coverage@10 |
|---|---:|---:|---:|---:|---:|---:|
| Popularity | 0,01890 | 0,00577 | 0,02056 | 0,04733 | 0,01950 | 0,03% |
| **Item-kNN** | **0,06467** | **0,01749** | **0,05395** | **0,10310** | **0,05010** | 3,69% |
| BPR | 0,03548 | 0,01095 | 0,03197 | 0,07658 | 0,02840 | 6,15% |
| ALS | 0,04904 | 0,01408 | 0,04409 | 0,08838 | 0,04170 | 3,80% |
| Content genre | 0,00403 | 0,00096 | 0,00267 | 0,00720 | 0,00240 | 3,07% |
| Content tags | 0,01181 | 0,00165 | 0,00682 | 0,01642 | 0,00630 | 3,03% |
| Hybrid ALS + genre | 0,05267 | 0,01489 | 0,04542 | 0,09143 | 0,04280 | 3,68% |
| Hybrid ALS + tags | 0,05350 | 0,01491 | 0,04586 | 0,09510 | 0,04240 | 3,60% |

Item-kNN được chọn theo NDCG@10 cao nhất trên validation. Mô hình tính cosine từ ma trận tương tác nhị phân, giữ tối đa 101 hàng xóm mỗi bài kể cả chính nó, rồi cộng độ tương đồng theo `log1p(số lượt nghe)` của người dùng. BPR dùng 64 factors và 50 vòng huấn luyện. ALS và hai bản hybrid giữ cấu hình đã chọn ở thí nghiệm trước. Cả hai hybrid lấy thêm điểm độ phổ biến. Coverage là tỷ lệ bài được đề xuất ít nhất một lần trên toàn catalog. Kết quả đo trên mẫu đầu file và một cấu hình BPR, nên phạm vi kết luận giới hạn ở benchmark này.

Trên test, Item-kNN cao hơn ALS 0,00986 NDCG@10, tương đương 22,4% tương đối. Khoảng tin cậy 95% của chênh lệch là [0,00155, 0,01855] qua bootstrap ghép cặp 2.000 lần theo người dùng. Mật độ của ma trận train là 0,2556%. Thời gian fit trên CPU cho ALS, Item-kNN và BPR lần lượt là 2,99 giây, 5,13 giây và 11,97 giây, đo riêng khỏi bước chuẩn bị và đánh giá.

### Bài chưa có lượt nghe trong tập train

Xếp hạng trong 76.589 bài chưa xuất hiện trong train. Test có 1.338 người dùng đủ điều kiện và 10.090 cặp liên quan; đánh giá 1.000 người dùng với seed 42.

| Phương pháp | Recall@10 | NDCG@10 |
|---|---:|---:|
| Ngẫu nhiên | 0,000125 | 0,000084 |
| Content genre | 0,000244 | 0,000382 |
| Content tags | 0,000348 | 0,000708 |

Tags có NDCG@10 cao nhất trong phép đo này, với điểm tuyệt đối rất thấp. Khoảng tin cậy ghép cặp 95% của chênh lệch tags trừ genre là [−0,000448, 0,001379], nên phép đo chưa đủ để phân biệt hai loại đặc trưng. Mô hình Item-kNN dựa trên tương tác nên các bài chưa từng được nghe cần nguồn tín hiệu nội dung riêng.

### Tái lập và nạp lại mô hình

Chạy từ root repo với các file timestamp, genre và tags dictionary trên Zenodo. Bước chuẩn bị tạo một thư mục run mới.

```bash
uv run --project recommender/training --locked python recommender/training/prepare.py \
  --config recommender/training/configs/temporal_benchmark.json
uv run --project recommender/training --locked python recommender/training/benchmark_temporal.py \
  artifacts/music4all-temporal-benchmark artifacts/music4all-temporal-benchmark/final_benchmark.json \
  --tags data/raw/music4all-onion/id_tags_dict.tsv.bz2
uv run --project recommender/training --locked python recommender/training/benchmark_temporal.py \
  artifacts/music4all-temporal-benchmark artifacts/music4all-temporal-benchmark/final_benchmark.json \
  --demo-user
```

Lệnh demo kiểm checksum của model Item-kNN, ma trận và hai mapping, rồi trả về ID bài và điểm. Có thể truyền ID mẫu sau `--demo-user`. Model và lịch sử nghe được giữ local trong `artifacts/`.

## Kiểm tra lặp lại trên mẫu người dùng từ toàn bộ file

Ngày 2026-12-03, pipeline quét **252.984.396 lượt nghe** của 119.140 người. Chọn 3.000 người có SHA-256 của cặp seed 42 và ID nhỏ nhất, rồi giữ toàn bộ **6.471.064 lượt nghe** của họ. Catalog có 109.269 bài. Cutoff toàn cục theo UTC là 2017-03-10 07:37:21 cho validation và 2018-09-20 08:44:00 cho test. Tập train có 1.101.993 cặp user–bài, validation có 103.301 và test có 94.095 cặp chưa thấy trong các tập trước. Cùng 649 người đủ điều kiện trên validation và 492 người trên test được dùng cho mọi phương pháp.

| Phương pháp | Validation NDCG@10 | Test NDCG@10 | Test Recall@10 |
|---|---:|---:|---:|
| Phổ biến | 0,02272 | 0,02903 | 0,00168 |
| **Item-kNN** | **0,08429** | **0,08555** | **0,00560** |
| ALS | 0,05929 | 0,06708 | 0,00488 |
| BPR | 0,05153 | 0,04858 | 0,00337 |
| Hybrid ALS + genre | 0,06500 | 0,07211 | 0,00458 |
| Hybrid ALS + tags | 0,06623 | 0,07784 | 0,00525 |

Item-kNN đứng đầu theo NDCG@10 trên validation và test. Chênh lệch với ALS trên test là 0,01847, với khoảng tin cậy bootstrap ghép cặp 95% [0,00501, 0,03248]. Recall@10 chia số bài trúng trong Top 10 cho toàn bộ số bài liên quan của mỗi người. Mẫu theo người dùng và mẫu đầu file có cutoff, nhóm người đánh giá và tập bài liên quan khác nhau. Báo cáo hai lần chạy riêng khi so sánh kết quả.

### Bài chưa xuất hiện trong train

Xếp hạng trong 67.166 bài có số lượt nghe train bằng 0. Dùng lịch sử train để tạo hồ sơ theo genre và tags. Mỗi tín hiệu được chia cho điểm lớn nhất trong nhóm ứng viên này trước khi trộn. Chọn trọng số theo NDCG@10 của 546 người validation, rồi đo trên 448 người test.

| Phương pháp | Validation NDCG@10 | Test NDCG@10 | Test Recall@10 |
|---|---:|---:|---:|
| Ngẫu nhiên | 0,00042 | 0,00199 | 0,00037 |
| **Genre** | **0,00772** | **0,00774** | **0,00101** |
| Genre 75% + tags 25% | 0,00502 | 0,00563 | 0,00091 |
| Genre 50% + tags 50% | 0,00543 | 0,00491 | 0,00059 |
| Genre 25% + tags 75% | 0,00606 | 0,00432 | 0,00054 |
| Tags | 0,00604 | 0,00418 | 0,00057 |

Genre được chọn trên validation và cao hơn ngẫu nhiên trên test 0,00575, khoảng tin cậy 95% [0,00235, 0,00932]. Khoảng tin cậy chênh lệch với tags bao gồm 0. Cả ba cấu hình trộn không cải thiện điểm so với genre trong lần chạy này. Điểm tuyệt đối vẫn thấp.

### Tái lập và trình diễn

```bash
uv run --project recommender/training --locked python recommender/training/prepare.py \
  --config recommender/training/configs/temporal_user_benchmark.json
uv run --project recommender/training --locked python recommender/training/benchmark_temporal.py \
  artifacts/music4all-full-user-benchmark artifacts/music4all-full-user-benchmark/final_benchmark.json \
  --tags data/raw/music4all-onion/id_tags_dict.tsv.bz2
```

Nếu đã giải nén toàn bộ file timestamp đã xác minh, có thể dùng `--timestamp-tsv` để tái sử dụng TSV. Artifact công khai xuất các cạnh Item-kNN tổng hợp. [Hướng dẫn nạp artifact và bảng tên bài cho demo cục bộ](../MUSIC4ALL_LOCAL_DEMO.md#demo-item-knn-sau-benchmark-theo-thời-gian)

## Deep learning với NeuMF

Chạy ngày 2026-12-03 trên cùng mẫu người dùng từ toàn bộ file, với cùng 649 người validation và 492 người test. Biến thể NeuMF kết hợp tích từng phần tử của embedding người dùng và bài hát với một mạng MLP có ba lớp ẩn 32, 16 và 8 đơn vị. Mỗi nhánh dùng embedding 16 chiều. Với mỗi cặp train, lấy ngẫu nhiên một bài đã xuất hiện trong train mà người dùng chưa nghe trong train. Mô hình học trên 1.101.993 cặp và có embedding cho 42.103 bài. [Bài báo Neural Collaborative Filtering](https://arxiv.org/abs/1708.05031)

Huấn luyện 12 epoch với seed 42 bằng PyTorch 2.10.0 trên 4 luồng CPU. Thời gian fit là 25,87 giây, tính riêng khỏi đánh giá. Đo validation sau mỗi 3 epoch và chọn epoch 6 theo NDCG@10. Test dùng checkpoint đã chọn và loại các bài người dùng đã nghe trong train hoặc validation. Khi đối chiếu, điểm Item-kNN được tính lại từ artifact và khớp báo cáo benchmark.

| Phương pháp | Validation NDCG@10 | Test NDCG@10 | Test Recall@10 |
|---|---:|---:|---:|
| **Item-kNN** | **0,08429** | **0,08555** | **0,00560** |
| NeuMF | 0,06596 | 0,07398 | 0,00395 |
| ALS | 0,05929 | 0,06708 | 0,00488 |
| BPR | 0,05153 | 0,04858 | 0,00337 |

NeuMF xếp hạng tốt hơn ALS và BPR theo NDCG@10 trong lần chạy này. Chênh lệch NDCG@10 của NeuMF trừ Item-kNN là −0,01157. Khoảng tin cậy ghép cặp 95% [−0,02556, 0,00181] bao gồm 0. Item-kNN vẫn có điểm cao nhất và được giữ làm mô hình chính của demo. Kết quả phản ánh một cấu hình NeuMF và một seed. NeuMF học từ lịch sử tương tác nên các bài chưa có lượt nghe trong train vẫn cần phương pháp dựa trên nội dung.

Chạy từ root repo sau khi đã tạo benchmark toàn file. Báo cáo JSON và checkpoint `.pt` được lưu cục bộ trong `artifacts/`.

```bash
uv sync --project recommender/training --locked
uv pip install --target artifacts/.neumf-deps --python recommender/training/.venv/bin/python 'torch==2.10.0'
PYTHONPATH="$PWD/artifacts/.neumf-deps" OPENBLAS_NUM_THREADS=1 \
  recommender/training/.venv/bin/python recommender/training/benchmark_neumf.py \
  artifacts/music4all-full-user-benchmark/final_benchmark.json \
  artifacts/music4all-full-user-benchmark/neumf_benchmark.json --epochs 12 --threads 4
```

## Lưu và kiểm tra lại chín phương pháp

`benchmark_temporal.py` lưu ma trận ALS và BPR theo định dạng của implicit, ma trận tương đồng Item-kNN, hai ma trận nội dung, điểm phổ biến và thứ tự mã bài. Hai cấu hình lai dùng chung ALS và độ phổ biến, mỗi cấu hình chọn một ma trận nội dung. BPR và NeuMF chỉ có hàng cho 42.103 bài đã có lượt nghe trong train. Dùng `warm_indices` trong tệp `*-ranking.npz` để quy về chỉ số của danh mục.

Để giữ nguyên báo cáo gốc và checkpoint NeuMF đã chọn ở epoch 6, chạy lại tám phương pháp còn lại trong thư mục riêng. Các lệnh sau dùng thư mục `prepared` và môi trường PyTorch ở bước trên.

```bash
BASE=artifacts/music4all-full-user-benchmark
OUT=artifacts/music4all-complete-17
OPENBLAS_NUM_THREADS=1 recommender/training/.venv/bin/python recommender/training/benchmark_temporal.py \
  "$BASE" "$OUT/models.json" --tags data/raw/music4all-onion/id_tags_dict.tsv.bz2
PYTHONPATH="$PWD/artifacts/.neumf-deps" OPENBLAS_NUM_THREADS=1 \
  recommender/training/.venv/bin/python recommender/training/temporal_inference.py \
  "$OUT/models.json" --neumf "$BASE/neumf_benchmark.json" --verify "$BASE/prepared"
```

`--verify` kiểm tra mã băm của các tệp, tính lại năm chỉ số trên validation và test cho bảng so sánh toàn danh mục rồi đối chiếu với các báo cáo. Bỏ `--verify "$BASE/prepared"` để xem Top-10 minh họa. Bỏ `--neumf` và đường dẫn kèm theo để chạy tám phương pháp không cần PyTorch.

Ví dụ dùng `--user` để chọn hàng người nghe đã học và `--tracks` để nhập lịch sử giả lập cho Item-kNN và nội dung. Các mô hình có embedding người dùng giữ nguyên hàng đã chọn. Ví dụ chỉ loại các bài đã nhập. Khi đánh giá, chương trình loại toàn bộ bài đã nghe theo quy tắc của từng tập.

Đây là các tệp dùng để tính điểm sau huấn luyện. Chúng không lưu đầy đủ trạng thái để tiếp tục một vòng huấn luyện bị gián đoạn. Giữ các tệp này trong nội bộ nhóm. Ví dụ độc lập không cần gửi kèm `user_ids.json` hay ma trận lịch sử nghe.
