# Demo nghe nhạc và gợi ý

Trang chủ có phần thử Item-kNN với sáu gu mẫu, kết hợp các bài đầu vào và so sánh với độ phổ biến. Mỗi kết quả giải thích bài đầu vào liên quan nhất và số người nghe chung trong tập huấn luyện. Catalog nghe và Music4All-Onion dùng hệ ID độc lập.

Phần **Tìm bài hát và nghệ sĩ** truy vấn catalog Apple Music tại Việt Nam theo từ khóa và mở trang chính thức của từng kết quả. Các bản phát hành YouTube đã chọn phát trong trang qua iframe chính thức. Có thể bật **Tìm bản phát trên YouTube** cho các bài tìm được bằng cách thêm biến môi trường phía server `YOUTUBE_DATA_API_KEY` vào dịch vụ web Render và triển khai lại. Biến này dùng khóa do project Google Cloud có bật YouTube Data API v3 cấp. Route tìm video chỉ yêu cầu các bản nhạc được phép nhúng và cung cấp liên kết mở trên YouTube khi nguồn đó cần thiết. [iTunes Search API](https://performance-partners.apple.com/search-api) · [YouTube Data API](https://developers.google.com/youtube/data/getting-started)

Phần **Thư viện nhạc mở** đọc các bản thu có giọng hát từ view `open_music_catalog` trong Supabase khi migration đã được áp dụng. Migration `202612020001_fma_open_music_catalog.sql` nhập 147 bài từ 10 nghệ sĩ và 14 album vào bảng `songs`, `artists`, `albums` và `song_artists` hiện có. Bản triển khai chưa áp dụng migration có tám bản thu mẫu. Các bài có giấy phép CC BY hoặc CC BY-SA ghi trên trang nguồn. Mỗi URL MP3 đã được kiểm tra bằng yêu cầu HTTP Range. PostgreSQL lưu metadata và URL. Trình phát truyền MP3 từ CDN của Free Music Archive qua route `/music/[id]` với hỗ trợ tua. [Hướng dẫn cấp phép của FMA](https://freemusicarchive.org/License_Guide)

Mục **Nghe tiếp** xếp hạng ứng viên theo độ tương đồng cosine của thể loại, ưu tiên thể loại hiếm trong catalog và cộng điểm cho cùng nghệ sĩ. Người dùng có thể đánh dấu nhiều bài hợp gu để đổi hồ sơ ngay trong phiên. Mỗi kết quả nêu thể loại chung hoặc nghệ sĩ, và có thể phát trực tiếp.

`/catalog` dùng Supabase Auth và catalog PostgreSQL. Gợi ý bài tiếp theo lấy tín hiệu từ nghệ sĩ trong phiên, bài yêu thích, bài nghe hết và độ phổ biến trong catalog. Trong tối đa 20 ứng viên, điểm được cộng khi một bài có ít nhất ba tài khoản nghe đủ 80% trong bảy ngày gần nhất. `/research` chạy thí nghiệm ALS trên ID Music4All-Onion và có [báo cáo Kaggle riêng](experiments/KAGGLE_V1_RUN.md). Hai catalog giữ hệ ID riêng.

## Tái tạo phần thử Item-kNN công khai

Chạy [benchmark temporal](experiments/ONION_FOLLOWUP.md#benchmark-chính-trên-5-triệu-lượt-nghe), sau đó xuất tập hàng xóm từ đúng artifact vừa đánh giá.

```bash
uv run --project recommender/training --locked python recommender/training/export_public_demo.py \
  artifacts/music4all-temporal-benchmark \
  artifacts/music4all-temporal-benchmark/final_benchmark.json \
  frontend/src/lib/recommendation-demo/graph.json
```

File công khai chứa 12 bài đầu vào, tối đa 24 hàng xóm mỗi bài, thông tin thể loại và điểm tổng hợp. Ngưỡng công bố là năm người nghe chung. Trang demo cộng độ tương đồng cosine cho các bài đầu vào có trọng số như nhau. Bảng kết quả học thuật dùng lịch sử train có trọng số và tập ứng viên đầy đủ theo giao thức đã công bố. ID người dùng, ma trận và artifact gốc nằm trong `artifacts/` local. [Music4All-Onion v2](https://zenodo.org/records/15394646)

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

Mở `http://localhost:3000/catalog`. Đăng ký bằng tài khoản demo local, tìm **Night Bus** hoặc **Aurora Lane**, phát preview, yêu thích và thêm bài vào một playlist. Catalog local có năm preview tổng hợp 24 giây do ứng dụng tạo. Khi chọn một bài của Aurora Lane, phần **Bài tiếp theo** ưu tiên bài cùng nghệ sĩ. Sau khi Skip, bài đó được loại khỏi gợi ý của phiên.

Trong PostgreSQL, `profiles`, `user_likes`, `playlists`, `playlist_songs` và `listening_events` kiểm quyền theo tài khoản bằng RLS. Backend gửi JWT người dùng đến Supabase, nhận sự kiện play/pause/seek/skip/complete và chống trùng theo cặp user/client event ID. Player tính riêng thời gian thực phát và vị trí trên thanh tua.

## Dữ liệu Jamendo

Importer cho phép duyệt các track ID cụ thể rồi upsert artist, album, song và quan hệ trong một giao dịch cho mỗi track. Card bài hát hiển thị link nguồn và giấy phép. Cấu hình `JAMENDO_CLIENT_ID` trong backend, sau đó xem trước danh sách với:

```bash
cd backend
uv run python -m app.scripts.import_jamendo <jamendo-track-id>
```

Sau khi đối chiếu quyền sử dụng của các bài đã chọn, thêm `--apply` và cấu hình `SUPABASE_SECRET_KEY` ở backend. File audio tiếp tục được phát từ trường stream của provider. Tài liệu nguồn mô tả riêng trường stream và trường tải file. [Jamendo Tracks API](https://developer.jamendo.com/v3.0/tracks)

## Triển khai

Backend có thể build bằng `docker build -f backend/Dockerfile -t music-recommendation-api .`. Đặt URL Supabase, publishable key và `BACKEND_CORS_ORIGINS` theo domain frontend. Image nhận cổng qua biến `PORT`.

Frontend chạy `npm ci`, `npm run build`, `npm run start` trong `frontend/`. Cấu hình các biến `NEXT_PUBLIC_*` trước bước build và đặt redirect URL của Supabase Auth theo domain web. Áp dụng migrations vào project Supabase đã đối chiếu theo [quy trình catalog](SUPABASE_CATALOG.md).

Blueprint `render.yaml` cấu hình hai dịch vụ Free ở Singapore, dùng Supabase Cloud cho Auth và PostgreSQL. Kết nối repo với [Render Blueprints](https://render.com/docs/infrastructure-as-code), chọn nhánh triển khai và điền URL cùng publishable key của Supabase. `NEXT_PUBLIC_API_BASE_URL` trỏ vào URL của dịch vụ API. `BACKEND_CORS_ORIGINS` chứa URL của dịch vụ web. Hai URL phải khớp chính xác với URL Render thực tế sau khi tạo dịch vụ. Cập nhật **Site URL** và redirect URL `<web-url>/catalog` trong Supabase Auth.

Demo cloud có thể dùng năm preview tổng hợp khi áp dụng `supabase/seed.sql` vào project demo mới. Trước lần trình bày, mở web và kiểm `/health` của API để dịch vụ Free khởi động lại nếu đã tạm dừng. [Giới hạn Render Free](https://render.com/docs/free)

Để kiểm tra đăng nhập trên cloud, dùng địa chỉ email của một thành viên hiện có trong tổ chức Supabase. Dịch vụ email mặc định chỉ gửi thư xác nhận cho các địa chỉ này. Cấu hình SMTP riêng trước khi mở đăng ký cho người dùng khác. Sau khi đăng nhập, phát **Night Bus**, lưu bài vào playlist và kiểm tra mục **Bài tiếp theo**. [Gửi email xác thực qua SMTP](https://supabase.com/docs/guides/auth/auth-smtp)

Blueprint giữ trình nghe nhạc trên cloud và đặt `NEXT_PUBLIC_RESEARCH_ENABLED=false`. Research API chạy local theo [hướng dẫn Kaggle V1](KAGGLE_V1_QUICKSTART.md) cùng artifact có lịch sử huấn luyện.
