# Gợi ý bài hát mới bằng Item-kNN và xếp hạng theo thời gian

Phần dưới ghi kết quả của bộ xếp lại 80 cây. Xem [thí nghiệm hợp nhất ứng viên và LambdaRank](HYBRID_RANKING.md) để đối chiếu các mô hình trên cùng lịch sử cập nhật.

**Hệ gợi ý · Nhóm 17 · Thí nghiệm bổ sung trên Music4All-Onion**

Với cùng dữ liệu cập nhật trước kỳ kiểm thử, hệ thống xếp lại ứng viên đạt **Precision@10 là 15,22%**, so với **9,76%** của Item-kNN. Trong 492 người đủ điều kiện, có 274 người nhận được ít nhất một bài trúng, tăng 66 người so với 208 người của Item-kNN cập nhật.

## Kết quả trên mẫu chính

Lấy mẫu 3.000 người theo mã băm với seed 42 như thí nghiệm gốc. Danh mục gồm 109.269 bài. Mỗi người nhận tối đa 10 gợi ý và một bài chỉ được tính trúng khi người đó nghe bài lần đầu trong dữ liệu ở kỳ kiểm thử. 492 người có ít nhất một bài đích hợp lệ, với tổng cộng 94.095 cặp người–bài. Mọi phương pháp đều loại các bài đã nghe trước mốc kiểm thử. Precision@10 chia số lần trúng cho 4.920 vị trí. Hit Rate@10 chia số người trúng ít nhất một bài cho 492.

| Lịch sử để tính điểm | Phương pháp | Trúng | Precision@10 | Hit Rate@10 | NDCG@10 | Recall@10 | Độ phủ |
|---|---|---:|---:|---:|---:|---:|---:|
| Đến trước 10/03/2017 | Item-kNN gốc | 401 | 8,15% | 37,80% | 0,08555 | 0,56% | 1,91% |
| Đến trước 10/03/2017 | Xếp lại | 422 | 8,58% | 43,09% | 0,09137 | 0,65% | 2,59% |
| Đến trước 20/09/2018 | Item-kNN cập nhật | 480 | 9,76% | 42,28% | 0,10149 | 0,75% | 1,82% |
| Đến trước 20/09/2018 | **Xếp lại** | **749** | **15,22%** | **55,69%** | **0,15907** | **1,56%** | **2,73%** |

- **Tách tác động của việc cập nhật.** Chỉ cập nhật lịch sử và ma trận tương đồng giúp Item-kNN tăng từ 401 lên 480 lần trúng. Với cùng lịch sử cập nhật, xếp lại giúp tăng thêm 269 lần trúng, tương ứng 5,47 điểm phần trăm Precision@10. Mức tăng tính từ số chưa làm tròn.
- **Độ ổn định.** So sánh theo từng người, lấy mẫu lại 2.000 lần với seed 42. Khi lịch sử được cập nhật, chênh lệch NDCG@10 giữa xếp lại và Item-kNN là +0,05758, khoảng tin cậy 95% [0,04061 đến 0,07490]. Khi giữ lịch sử cũ, mức tăng là +0,00581 và khoảng tin cậy [−0,00770 đến 0,01889] còn chứa 0.
- **Đối chứng xu hướng.** Nếu chỉ xếp theo số người nghe riêng biệt trong 30 hoặc 180 ngày gần mốc test và loại bài đã nghe, Precision@10 lần lượt là 5,43% và 5,10%. Hai đối chứng bổ sung này được tính sau khi chốt mô hình.
- **Giới hạn.** 218 người vẫn chưa trúng bài nào. Danh sách ứng viên cần cạnh tương đồng dương nên chưa phục vụ bài hoàn toàn mới. Kết quả là đối chiếu với nhật ký nghe, không đo trực tiếp người dùng có thích gợi ý hay không. Bộ dữ liệu không có nhãn về những bài người nghe đã nhìn thấy nhưng bỏ qua.

## Kiểm tra trên nhóm người nghe khác

Giữ nguyên 80 cây đã học, cùng mốc thời gian và quy tắc chấm điểm. Loại toàn bộ người thuộc mẫu chính, sau đó chọn 3.000 người theo thứ tự SHA-256 của seed và mã người trong số những người có lượt nghe trước mốc xác thực. Dựng lại ma trận tương đồng và thống kê từ lịch sử của nhóm mới. Không huấn luyện lại các cây trên nhóm này. Có **464 người** với tổng cộng 101.368 cặp hợp lệ ở kỳ kiểm thử. Hai mẫu không trùng người, vẫn dùng chung danh mục và giai đoạn.

| Lịch sử | Phương pháp | Trúng | Precision@10 | Người trúng | Hit Rate@10 | NDCG@10 |
|---|---|---:|---:|---:|---:|---:|
| Giữ nguyên | Item-kNN | 338 | 7,28% | 171 | 36,85% | 0,07969 |
| Giữ nguyên | Xếp lại | 433 | 9,33% | 202 | 43,53% | 0,09994 |
| Cập nhật | Item-kNN | 470 | 10,13% | 225 | 48,49% | 0,10257 |
| Cập nhật | Xếp lại | 713 | 15,37% | 288 | 62,07% | 0,16313 |

Với lịch sử cập nhật, chênh lệch NDCG@10 là +0,06056, khoảng tin cậy ghép cặp 95% [0,04236 đến 0,07932]. Kết quả lặp lại trên nhóm thứ hai giúp kiểm tra khả năng áp dụng ngoài nhóm ban đầu. Tập kiểm thử chính từng được dùng để phân tích sai số trong báo cáo trước.

## Cách huấn luyện và chọn mô hình

1. Chia theo UTC tại 10/03/2017 07:37:21 và 20/09/2018 08:44:00. Trong phần huấn luyện, lấy hai mốc phụ ngày 10/03/2014 và 10/09/2015 lúc 07:37:21. Ở mỗi mốc, dựng đặc trưng chỉ từ lượt nghe trước mốc rồi gán nhãn theo bài mới được nghe từ mốc đó tới trước mốc tiếp theo. Kết thúc gán nhãn trước kỳ xác thực.
2. Tạo tối đa 200 ứng viên từ mỗi cách tính điểm gồm Item-kNN gốc, ưu tiên gần đây, bình phương độ tương đồng và ưu tiên gần đây kết hợp xu hướng. Hợp các danh sách, bỏ trùng và loại bài đã nghe. Không thêm bài đích vào tập ứng viên. Ma trận lưu tối đa 101 hàng xóm mỗi bài, có thể gồm chính bài đó.
3. Trọng số gốc là log(1 + số lượt nghe). Với phiên bản theo thời gian, nhân thêm 0,15 + 0,85 × 2^(−d/120), trong đó d là số ngày từ lần nghe bài gần nhất đến sự kiện cuối trong hồ sơ người đó. Điểm kết hợp xu hướng nhân thêm căn bậc hai của (số người nghe trong 180 ngày + 2) / (tổng số người từng nghe + 10).
4. Huấn luyện `HistGradientBoostingClassifier` trên 679.324 dòng ứng viên, trong đó 34.107 dòng trúng. Mô hình có 80 cây, độ sâu tối đa 4, tốc độ học 0,08. 20 đặc trưng gồm các điểm gợi ý, số người nghe theo cửa sổ thời gian, độ mới, lịch sử nghệ sĩ và album, độ dài hồ sơ và thời gian từ lần nghe cuối. Mã người và mã bài không được đưa trực tiếp vào cây. Nghệ sĩ và album lấy từ danh mục tĩnh `id_information.csv`, giả định thông tin danh mục đã sẵn có.
5. Chọn theo NDCG@10 trên 649 người xác thực, rồi giữ nguyên các cây. Với lịch sử cập nhật, chỉ làm mới hồ sơ và thống kê từ 5.823.957 lượt nghe trước mốc test, gồm cả các lượt nghe lặp. Không dùng sự kiện thuộc kỳ kiểm thử để tạo đặc trưng.

| Phương án trên validation | Precision@10 | NDCG@10 |
|---|---:|---:|
| Item-kNN | 8,01% | 0,08429 |
| Ưu tiên gần đây | 9,51% | 0,09796 |
| Bình phương độ tương đồng | 8,44% | 0,08771 |
| Gần đây và xu hướng | 10,20% | 0,11280 |
| Kết hợp thứ hạng của Item-kNN và cây | 11,62% | 0,12022 |
| **Xếp lại bằng cây tăng cường** | **13,20%** | **0,14207** |

Các phương án trong bảng là những phương án đưa vào lần so sánh chính. Trước đó nhóm có thử trên validation các mức giảm trọng số cho cặp bài ít người nghe chung. Các mô hình ALS, BPR và NeuMF trong báo cáo cũ chưa được huấn luyện lại với lịch sử cập nhật. Khi so sánh với các mô hình đó, dùng hàng có cùng mốc tháng 3/2017.

## Tái lập trong repo

Dùng môi trường huấn luyện đã khóa phiên bản trong `recommender/training`. Cần có dữ liệu Music4All-Onion, bảng thông tin bài hát và benchmark theo thời gian trên mẫu 3.000 người như hướng dẫn trong `docs/experiments/ONION_FOLLOWUP.md`. Thay OUT bằng thư mục trống nếu muốn giữ nguyên bản chạy hiện có. Các lệnh đọc file nén gốc và dùng thư mục tạm để giải nén. Nếu đã có TSV giải nén từ đúng nguồn, có thể truyền `--timestamp-tsv` cho lệnh đầu và lệnh cuối.

```bash
BASE=artifacts/music4all-full-user-benchmark/final_benchmark.json
OUT=artifacts/music4all-rerank-17
META=data/raw/music4all-metadata
SRC=data/raw/music4all-onion/userid_trackid_timestamp.tsv.bz2
PY=recommender/training/.venv/bin/python
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=4 LOKY_MAX_CPU_COUNT=4
"$PY" recommender/training/temporal_context.py "$BASE" "$OUT" "$SRC"
"$PY" recommender/training/benchmark_rerank.py select "$BASE" "$OUT" "$META"
"$PY" recommender/training/benchmark_rerank.py test "$BASE" "$OUT" "$META"
"$PY" recommender/training/benchmark_rerank.py verify "$BASE" "$OUT" "$META"
"$PY" recommender/training/replicate_rerank.py "$BASE" "$OUT" "$META" "$SRC"
```

Để xem Top-10 minh họa, dùng lịch sử giả lập. Lệnh dưới đây hiển thị tên bài khi có bảng thông tin cục bộ.

```bash
"$PY" recommender/training/rerank_demo.py "$OUT" --metadata-root "$META"
```

Các tệp `selection.json`, `test_results.json`, `verification.json` và `replication.json` lần lượt ghi lựa chọn trên validation, điểm của hai cách dùng lịch sử, kiểm tra mô hình sau khi nạp lại và kết quả nhóm thứ hai. Không đưa `past.npz`, danh sách người dùng hoặc lịch sử nghe lên kho công khai.
