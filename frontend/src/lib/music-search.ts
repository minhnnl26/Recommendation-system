export type MusicSearchTrack = {
  id: string;
  title: string;
  artist: string;
  detail: string;
  source: "YouTube" | "Apple Music";
  url: string;
};

export type MusicSearchResponse = {
  tracks: MusicSearchTrack[];
  catalogUnavailable: boolean;
};

const officialVideos = [
  ["Nơi Này Có Anh", "Sơn Tùng M-TP", "FN7ALfpGxiI"],
  ["See Tình", "Hoàng Thùy Linh", "gJHSDZfJrRY"],
  ["Bước Qua Nhau", "Vũ.", "ixdSsW5n2rI"],
  ["Lối Nhỏ", "Đen feat. Phương Anh Đào", "KKc_RMln5UY"],
  ["Đừng Làm Trái Tim Anh Đau", "Sơn Tùng M-TP", "7u4g483WTzw"],
  ["Ước Gì", "Mỹ Tâm", "On81-1xvt8o"],
  ["Ngủ Một Mình", "HIEUTHUHAI feat. Negav", "STjzkjnLlZ4"],
  ["Có Chàng Trai Viết Lên Cây", "Phan Mạnh Quỳnh", "EUEUZDV-in0"],
  ["Blank Space", "Taylor Swift", "e-ORhEE9VVg"],
  ["Shape of You", "Ed Sheeran", "JGwWNGJdvx8"],
  ["Yellow", "Coldplay", "yKNxeF4KMsY"],
  ["Blinding Lights", "The Weeknd", "4NRXx6U8ABQ"],
  ["Anti-Hero", "Taylor Swift", "b1kbLwvqugk"],
] as const;

export const featuredMusic: MusicSearchTrack[] = officialVideos.map(([title, artist, id]) => ({
  id: `youtube-${id}`,
  title,
  artist,
  detail: "Bản phát hành chính thức",
  source: "YouTube",
  url: `https://www.youtube.com/watch?v=${id}`,
}));

export function normalizeMusicQuery(text: string): string {
  return text.normalize("NFD").toLowerCase().replace(/\p{M}/gu, "").replace(/đ/g, "d")
    .replace(/[^\p{L}\p{N}]+/gu, " ").trim();
}
