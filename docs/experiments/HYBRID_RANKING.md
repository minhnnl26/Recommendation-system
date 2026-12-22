# Nhóm 17 · Gợi ý bài hát bằng mô hình hai giai đoạn

**Kết quả chính.** Trên mẫu 492 người, LambdaRank xếp trúng 817 trong 4.920 vị trí. Có 301 người nhận ít nhất một bài trúng. Với nhóm mới gồm 450 người đủ điều kiện, hai con số tương ứng là 776/4.500 và 282/450. Mỗi bài chỉ tính một lần cho mỗi người. Nhãn trúng là một bài chưa nghe trước mốc dự đoán xuất hiện trong nhật ký sau mốc đó. Nhãn này không đo mức hài lòng trực tiếp.

## Thử nhanh sau khi giải nén ZIP riêng của nhóm

Mở terminal tại thư mục chứa `hybrid_demo.py` và dùng Python 3.11. Bản minh họa suy luận trên CPU, không cần tài khoản đám mây hoặc dữ liệu lịch sử gốc. Trên macOS, nếu LightGBM báo thiếu libomp.dylib, cài thư viện bằng `brew install libomp`.

```bash
python -m pip install -r requirements.txt
python hybrid_demo.py --profile pop
python hybrid_demo.py --profile rock
python hybrid_demo.py --tracks WMPyZbE6EvI5f4wF aUK9S7VD2EMvvqXt --days-ago 2 1
```

Mỗi mã đại diện cho một lượt nghe. Có thể lặp mã và đổi số ngày trước mốc dự đoán. Với hồ sơ mới, chương trình giải bước cập nhật người dùng của ALS trên các nhân tố bài đã học, sau đó tính lại ứng viên và điểm của cây. Chỉ hai hồ sơ minh họa và ví dụ mặc định có sẵn tên bài trong gói. Thêm `--metadata-root DUONG_DAN_THU_MUC` chứa id_information.csv để hiển thị tên cho các bài khác. Có thể chạy từ repo bằng cách truyền đường dẫn thư mục ZIP đã giải nén ngay sau tên tập lệnh.

- `top10.json` và `profiles.json` chứa đầu ra mẫu. Trường sources liệt kê các nguồn đề xuất bài. largest_effects ghi ba đóng góp có trị tuyệt đối lớn nhất vào điểm thô. Tổng đủ 32 đóng góp cộng baseline bằng score. Điểm âm vẫn có thể đứng đầu. Không quy đổi điểm này thành xác suất.
- `lambdarank.txt` và `binary.txt` là mô hình LightGBM đã học. `control/` chứa ma trận Item-kNN, thống kê bài, thứ tự mã bài và bộ xếp hạng cũ. `genre.npz` là ma trận đặc trưng thể loại.
- `refit/als.npz`, `refit/bpr.npz`, `refit/neumf.pt` là trọng số đã cập nhật đến trước kỳ kiểm thử. `warm.npy` ánh xạ các cột của BPR và NeuMF về danh mục. Không lưu trạng thái optimizer. Gói chứa nhân tố ẩn, chỉ chia sẻ riêng trong nhóm. Không kèm nhật ký hay bảng mã người nghe.
- `metrics.csv` tổng hợp cả hai nhóm. `selection.json` ghi lựa chọn, kết quả loại từng thành phần và mã kiểm tra. `results.json` lưu so sánh ghép cặp. `refit/results.json` lưu điểm của ba mô hình huấn luyện lại. Thư mục training chứa mã thí nghiệm.

## Thiết kế

Dùng danh mục Music4All-Onion v2 gồm 109.269 bài và hai mốc UTC 10/03/2017 07:37:21, 20/09/2018 08:44:00. Hai cửa sổ học xếp hạng bắt đầu vào 10/03/2014 và 10/09/2015 lúc 07:37:21. Chỉ sử dụng sự kiện trước đầu mỗi cửa sổ để tạo đặc trưng. Gán nhãn theo bài mới xuất hiện trong cửa sổ. Kết thúc học trước kỳ xác thực. Danh mục, thể loại và nghệ sĩ được giả định có sẵn.

Mỗi người có tối đa 200 bài từ mỗi biến thể Item-kNN (gốc, gần đây, bình phương cosine, gần đây kết hợp xu hướng), 150 từ ALS, 100 từ thể loại, 100 từ nghệ sĩ kết hợp thể loại và 150 từ xu hướng. Loại bài đã nghe, gộp trùng và giữ các nguồn đã đưa bài vào. Không ép bài đúng vào danh sách. Đánh giá trên tất cả bài đích, kể cả bài không được tìm thấy.

Hai cửa sổ có 2.237 nhóm người theo thời điểm, 1.558.307 dòng và 53.528 nhãn dương. Dùng 32 đặc trưng, không dùng trực tiếp mã bài hoặc mã người để chia cây. LightGBM 4.6.0 học theo cặp trong nhóm với LambdaRank hoặc theo từng dòng với phân loại nhị phân. Tốc độ học 0,05, tối đa 15 lá, ít nhất 100 quan sát mỗi lá, L2 bằng 2. Thử 40, 80, 120, 160 cây và chọn theo NDCG@10 trên 649 người. LambdaRank 120 cây đạt 0,16487. Phân loại 160 cây đạt 0,15662 và đối chứng HistGradientBoosting 80 cây đạt 0,14207. Chốt lựa chọn trước khi chấm kiểm thử.

| Mẫu chính, cùng lịch sử cập nhật | NDCG@10 | Precision@10 | Trúng | Người trúng |
|---|---:|---:|---:|---:|
| BPR | 0,05850 | 5,49% | 270 | 158 |
| ALS | 0,07563 | 7,50% | 369 | 185 |
| NeuMF, 6 vòng | 0,08622 | 8,39% | 413 | 213 |
| Item-kNN | 0,10149 | 9,76% | 480 | 208 |
| Xếp lại cũ | 0,15907 | 15,22% | 749 | 274 |
| Phân loại nhị phân | 0,17362 | **17,01%** | 837 | 291 |
| LambdaRank | **0,17658** | 16,61% | 817 | **301** |

Trên mẫu chính đã từng dùng phân tích sai số, chênh lệch NDCG@10 với bộ xếp lại cũ là +0,01751, khoảng bootstrap ghép cặp 95% [0,00224 đến 0,03194]. Trên mẫu mới, chênh lệch là +0,02151 [0,00614 đến 0,03654]. Mỗi lần dùng 2.000 mẫu lặp theo người, seed 42. Nhóm mới lấy 3.000 người tiếp theo theo thứ tự SHA-256(seed và mã người), sau khi loại mẫu chính và bỏ qua 3.000 người đã dùng kiểm tra lần trước. Dựng lại Item-kNN, ALS và thống kê bằng lịch sử riêng trước mốc của họ. Giữ nguyên các cây. Hai nhóm có chung danh mục và giai đoạn. Đây chưa phải kiểm chứng ở mốc thời gian mới.

Đối chiếu bổ sung sau kiểm thử giữa LambdaRank và phân loại nhị phân cho chênh lệch NDCG@10 trên mẫu chính là +0,00296 [−0,00930 đến 0,01504] và trên mẫu mới là +0,00214 [−0,01138 đến 0,01454]. Cả hai khoảng đều chứa 0. Lựa chọn LambdaRank dựa trên xác thực. Chưa đủ bằng chứng để khẳng định nó tốt hơn ổn định so với mô hình nhị phân.

| Thành phần bỏ đi trên validation | Chỉ bỏ nguồn khi suy luận | Bỏ nhóm đặc trưng, học lại |
|---|---:|---:|
| Không bỏ | 0,16487 | 0,16487 |
| Item-kNN | 0,15851 | 0,15952 |
| ALS | 0,16474 | 0,15716 |
| Nội dung, nghệ sĩ | 0,16241 | 0,13184 |
| Xu hướng và độ mới | 0,16457 | 0,12057 |

Cột trái giữ điểm các bài vẫn được nguồn khác tìm thấy. Cột phải giữ nguyên ứng viên và số cây. Có đặc trưng sử dụng đồng thời nhiều tín hiệu nên không cộng trực tiếp các mức giảm. Với mẫu chính, tỷ lệ cặp đích tìm thấy trước xếp hạng tăng từ 8,53% lên 13,66%. Độ phủ Top 10 giảm từ 2,73% xuống 2,22%. Trong 16.821 cặp đích thuộc bài chưa có lượt nghe trước mốc, hệ tìm được 599 cặp ở bước đầu và không đưa được bài lạnh nào vào Top 10. Ở nhóm mới chỉ một cặp lạnh trúng. Đây là hạn chế cần kiểm chứng tiếp.

## Tái lập thí nghiệm từ thư mục gốc của repo

Cần mẫu theo người và NeuMF trong ONION_FOLLOWUP.md, mô hình đối chứng và past.npz trong ITEM_KNN_RERANK.md cùng hai nguồn dữ liệu gốc. Gói minh họa không chứa các tệp lịch sử. Dùng thư mục đầu ra mới nếu muốn giữ nguyên kết quả trước. Cần khoảng 10 GB dung lượng tạm khi tách nhóm.

```bash
T=recommender/training
P="$T/.venv/bin/python"
BASE=artifacts/music4all-full-user-benchmark
PREV=artifacts/music4all-rerank-17
META=data/raw/music4all-metadata
OUT=artifacts/music4all-final-17
SRC=data/raw/music4all-onion/userid_trackid_timestamp.tsv.bz2
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=4 LOKY_MAX_CPU_COUNT=4
uv pip install --python "$P" --target artifacts/.lgb-deps --no-deps lightgbm==4.6.0
uv pip install --python "$P" --target artifacts/.neumf-deps torch==2.10.0
export PYTHONPATH="$PWD/artifacts/.lgb-deps"
"$P" "$T/final_cohort.py" "$BASE" "$SRC" "$OUT/external"
set -- "$BASE" "$PREV" "$META" "$OUT"
PYTHONPATH="$PWD/artifacts/.neumf-deps" "$P" "$T/refit_baselines.py" fit "$@"
"$P" "$T/prepare_hybrid.py" "$@"
"$P" "$T/select_hybrid.py" "$@"
"$P" "$T/evaluate_hybrid.py" "$@"
PYTHONPATH="$PWD/artifacts/.neumf-deps" "$P" "$T/refit_baselines.py" test "$@"
"$P" "$T/package_hybrid.py" "$@"
```

Việc nạp lại đúng trọng số giúp kiểm tra suy luận. Khi huấn luyện lại trên môi trường khác, các phép toán song song và xử lý điểm bằng nhau có thể gây chênh lệch nhỏ. Không trộn tệp kết quả của các lần chạy.
