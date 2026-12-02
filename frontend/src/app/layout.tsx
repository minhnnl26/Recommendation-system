import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Music Recommendation · Đồ án Hệ gợi ý",
  description: "Thử mô hình Item-kNN trên Music4All-Onion, xem kết quả đánh giá và khám phá nhạc có giấy phép mở.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="vi">
      <body>{children}</body>
    </html>
  );
}
