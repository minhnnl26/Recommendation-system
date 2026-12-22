# Báo cáo Hệ gợi ý của Nhóm 17

[Bản PDF](HeGoiY_Nhom17.pdf) và [mã LaTeX](main.tex) dùng trong kho công khai đã lược thông tin cá nhân trên bìa. Để biên dịch, giữ thư mục `figures/` cạnh `main.tex` rồi chạy XeLaTeX ba lần hoặc `tectonic main.tex`. Không cần dữ liệu huấn luyện để biên dịch.

## Đối chiếu kết quả

- Mục 5.6 đến 5.10 trình bày [thí nghiệm hai giai đoạn](../experiments/HYBRID_RANKING.md), [lựa chọn trên validation](results/hybrid/selection.json) và [so sánh trên hai nhóm kiểm thử](results/hybrid/metrics.csv).
- [Kết quả ghép cặp](results/hybrid/results.json) lưu chênh lệch NDCG và khoảng tin cậy. [Hai hồ sơ giả lập](results/hybrid/profiles.json) minh họa Mục 6.6.
- [Mã huấn luyện và suy luận](../../recommender/training) nằm trong repo. Để chạy lại phần đối chứng, xem [thí nghiệm ban đầu](../experiments/ONION_FOLLOWUP.md) và [bộ xếp hạng 80 cây](../experiments/ITEM_KNN_RERANK.md).
- Sau khi chuẩn bị mẫu theo người nghe, chạy `python -m docs.report.diagnostics` và `python -m docs.report.short_profiles` từ thư mục gốc trong môi trường huấn luyện để kiểm tra các phân tích ban đầu. Hai tập lệnh `draw_figures.py` và `draw_rank_intervals.py` dùng ReportLab và phông Arial. Có thể đặt đường dẫn phông thường và đậm qua `REPORT_REGULAR` và `REPORT_BOLD`.
