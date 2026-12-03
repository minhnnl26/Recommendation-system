# Demo tìm nhạc và gợi ý

Trang chủ có phần thử Item-kNN với sáu gu mẫu, kết hợp các bài đầu vào và so sánh với độ phổ biến. Mỗi kết quả giải thích bài đầu vào liên quan nhất và số người nghe chung trong tập huấn luyện. Catalog tìm kiếm và Music4All-Onion dùng hệ ID độc lập.

Phần **Tìm bài hát và nghệ sĩ** truy vấn catalog Apple Music tại Việt Nam theo từ khóa. Một số bản phát hành có liên kết YouTube chính thức được hiển thị khi khớp từ khóa. Mỗi kết quả mở trang nguồn trong tab mới. [iTunes Search API](https://performance-partners.apple.com/search-api)

`/catalog` dùng Supabase Auth và catalog PostgreSQL để lưu lượt thích và playlist. Người dùng đã đăng nhập có thể chọn một bài làm đầu vào gợi ý. Backend xếp hạng dựa trên nghệ sĩ của bài đầu vào, lượt thích, tín hiệu lịch sử và độ phổ biến trong catalog. Bản local `/research` cho phép tìm bài trong Music4All-Onion và đưa bài tìm được vào Item-kNN. [Chạy bản dành cho thành viên nhóm](MUSIC4ALL_LOCAL_DEMO.md#chạy-bản-dành-cho-thành-viên-nhóm)

## Tái tạo phần thử Item-kNN công khai

Chạy [benchmark mẫu người dùng từ toàn bộ file](experiments/ONION_FOLLOWUP.md#kiểm-tra-lặp-lại-trên-mẫu-người-dùng-từ-toàn-bộ-file), sau đó xuất tập hàng xóm từ đúng artifact vừa đánh giá.

```bash
uv run --project recommender/training --locked python recommender/training/export_public_demo.py \
  artifacts/music4all-full-user-benchmark \
  artifacts/music4all-full-user-benchmark/final_benchmark.json \
  frontend/src/lib/recommendation-demo/graph.json \
  --neumf artifacts/music4all-full-user-benchmark/neumf_benchmark.json \
  --catalog recommender/demo/item-knn-public.npz
```

File JSON công khai chứa 12 bài đầu vào, tối đa 24 hàng xóm mỗi bài, thông tin thể loại và điểm tổng hợp. File NPZ dùng cho bản nhóm giữ toàn bộ catalog và 1.723.119 cạnh có hướng từ artifact đã đánh giá. Mỗi cạnh có ít nhất năm người nghe chung. Hai demo cộng độ tương đồng cosine cho các bài đầu vào có trọng số như nhau. Bảng kết quả học thuật dùng lịch sử train có trọng số và tập ứng viên đầy đủ. ID người dùng, ma trận tương tác và artifact gốc nằm trong `artifacts/` local. [Music4All-Onion v2](https://zenodo.org/records/15394646)

[Demo nghiên cứu cục bộ](MUSIC4ALL_LOCAL_DEMO.md#demo-item-knn-sau-benchmark-theo-thời-gian) cho phép tìm theo tên bài, chọn hồ sơ mẫu và dùng toàn bộ artifact Item-kNN.

## Chạy local

Từ root repo, với Docker Desktop đang chạy:

```bash
npx --yes supabase@2.39.2 start
```

Dùng URL và anon key local mà Supabase CLI cung cấp. Phiên bản CLI này đọc cấu hình PostgreSQL 15 đang dùng trong repo. Tạo `backend/.env` và `frontend/.env.local` từ các file mẫu tương ứng. Backend cần `SUPABASE_URL` và `SUPABASE_PUBLISHABLE_KEY`. Frontend cần `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` và `NEXT_PUBLIC_API_BASE_URL=http://localhost:8000`.

```bash
uv sync --project backend --locked --python 3.11
uv run --project backend --locked --python 3.11 \
  python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Trong terminal khác:

```bash
npm --prefix frontend ci
npm --prefix frontend run dev
```

Mở `http://localhost:3000/catalog`. Đăng ký bằng tài khoản demo local, tìm **Night Bus** hoặc **Aurora Lane**, lưu yêu thích và thêm bài vào playlist. Bấm **Dùng làm bài đầu vào** để xem danh sách **Gợi ý cho bạn** thay đổi.

Trong PostgreSQL, `profiles`, `user_likes`, `playlists`, `playlist_songs` và `listening_events` kiểm quyền theo tài khoản bằng RLS. Backend gửi JWT người dùng đến Supabase và chống trùng sự kiện theo cặp user/client event ID.

## Dữ liệu Jamendo

Importer cho phép duyệt các track ID cụ thể rồi upsert artist, album, song và quan hệ trong một giao dịch cho mỗi track. Card bài hát dẫn tới trang nguồn. Cấu hình `JAMENDO_CLIENT_ID` trong backend, sau đó xem trước danh sách với:

```bash
cd backend
uv run python -m app.scripts.import_jamendo <jamendo-track-id>
```

Sau khi đối chiếu quyền sử dụng của các bài đã chọn, thêm `--apply` và cấu hình `SUPABASE_SECRET_KEY` ở backend. [Jamendo Tracks API](https://developer.jamendo.com/v3.0/tracks)

## Triển khai

Backend có thể build bằng `docker build -f backend/Dockerfile -t music-recommendation-api .`. Đặt URL Supabase, publishable key và `BACKEND_CORS_ORIGINS` theo domain frontend. Image nhận cổng qua biến `PORT`.

Frontend chạy `npm ci`, `npm run build`, `npm run start` trong `frontend/`. Cấu hình các biến `NEXT_PUBLIC_*` trước bước build và đặt redirect URL của Supabase Auth theo domain web. Áp dụng migrations vào project Supabase đã đối chiếu theo [quy trình catalog](SUPABASE_CATALOG.md).

Blueprint `render.yaml` cấu hình hai dịch vụ Free ở Singapore, dùng Supabase Cloud cho Auth và PostgreSQL. Kết nối repo với [Render Blueprints](https://render.com/docs/infrastructure-as-code), chọn nhánh triển khai và điền URL cùng publishable key của Supabase. `NEXT_PUBLIC_API_BASE_URL` trỏ vào URL của dịch vụ API. `BACKEND_CORS_ORIGINS` chứa URL của dịch vụ web. Hai URL phải khớp chính xác với URL Render thực tế sau khi tạo dịch vụ. Cập nhật **Site URL** và redirect URL `<web-url>/catalog` trong Supabase Auth.

Demo cloud có thể dùng bản ghi mẫu khi áp dụng `supabase/seed.sql` vào project demo mới. Trước lần trình bày, mở web và kiểm `/health` của API để dịch vụ Free khởi động lại nếu đã tạm dừng. [Giới hạn Render Free](https://render.com/docs/free)

Để kiểm tra đăng nhập trên cloud, dùng địa chỉ email của một thành viên hiện có trong tổ chức Supabase. Dịch vụ email mặc định chỉ gửi thư xác nhận cho các địa chỉ này. Cấu hình SMTP riêng trước khi mở đăng ký cho người dùng khác. Sau khi đăng nhập, lưu **Night Bus** vào playlist và chọn bài làm đầu vào gợi ý. [Gửi email xác thực qua SMTP](https://supabase.com/docs/guides/auth/auth-smtp)

Blueprint đặt `NEXT_PUBLIC_RESEARCH_ENABLED=false`. Thành viên nhóm chạy Research API trên máy cá nhân bằng [hướng dẫn demo](MUSIC4ALL_LOCAL_DEMO.md#chạy-bản-dành-cho-thành-viên-nhóm).
