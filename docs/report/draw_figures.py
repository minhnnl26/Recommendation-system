import math
import os
from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

out = Path(__file__).resolve().parent / "figures"
for key, env, file in [
    ("R", "REPORT_REGULAR", "Arial.ttf"),
    ("B", "REPORT_BOLD", "Arial Bold.ttf"),
]:
    font = os.environ.get(env, str(Path("/System/Library/Fonts/Supplemental") / file))
    pdfmetrics.registerFont(TTFont(key, font))
c = HexColor
dark = "#173C42"
green = "#076C63"
ochre = "#AA551E"
mid = "#53646E"
blue = "#4E6D84"
light = "#D5E0E0"


def start(name, h):
    global fig, H
    H = h
    fig = Canvas(str(out / (name + ".pdf")), pagesize=(460, h), invariant=1)
    fig.setAuthor("Nhóm 17")
    fig.setTitle(name)


def label(x, y, t, size=10, font="R", col=dark, a="l"):
    fig.setFillColor(c(col))
    fig.setFont(font, size)
    {"l": fig.drawString, "r": fig.drawRightString, "c": fig.drawCentredString}[a](
        x, H - y, t
    )


def line(x, y, u, v, col=light, w=0.6):
    fig.setLineWidth(w)
    fig.setStrokeColor(c(col))
    fig.line(x, H - y, u, H - v)


def box(x, y, w, h, col):
    fig.setFillColor(c(col))
    fig.rect(x, H - y - h, w, h, stroke=0, fill=1)


def arrow(x, y, u, v):
    line(x, y, u, v, mid, 1.15)
    angle = math.atan2(v - y, u - x)
    for a in [-0.48, 0.48]:
        line(u, v, u - 5 * math.cos(angle + a), v - 5 * math.sin(angle + a), mid, 1.15)


def node(x, y, w, h, a, b, active=False):
    box(x, y, w, h, "#E4F2ED" if active else "#EFF3F5")
    box(x, y, 2.4, h, green if active else blue)
    label(x + w / 2, y + h / 2 - 2, a, 10, "B", dark, "c")
    label(x + w / 2, y + h / 2 + 11, b, 9, "R", mid, "c")


def pct(v):
    return ("%.1f" % (v * 100)).replace(".", ",") + "%"


start("phan-bo", 175)
for x, t, color in [(123, "Tỷ lệ số bài", blue), (255, "Tỷ lệ cặp kiểm thử", green)]:
    box(x, 4, 14, 7, color)
    label(x + 19, 11, t, 9.8, "B", color)
for t in range(0, 71, 10):
    x = 116 + 4.66 * t
    line(x, 23, x, 153)
    label(x, 167, str(t) + "%", 9, "R", mid, "c")
for i, (a, b, d) in enumerate(
    [
        ("Chưa có ai nghe", 67166, 33334),
        ("1–4 người", 8959, 5743),
        ("5–19 người", 15767, 15152),
        ("20–99 người", 15678, 29481),
        ("Từ 100 người", 1699, 10385),
    ]
):
    y = 28 + 26 * i
    label(105, y + 10, a, 10, "R", dark, "r")
    for p, k in enumerate([b / 109269, d / 94095]):
        col = [blue, green][p]
        box(116, y + 9 * p, 466 * k, 6.6, col)
        label(120 + 466 * k, y + 6.5 + 9 * p, pct(k), 8.8, "B", col)
fig.save()
start("neumf", 142)
node(2, 9, 109, 45, "GMF", "Hai vectơ 16 chiều")
node(2, 83, 109, 45, "MLP", "Hai vectơ 16 chiều")
node(137, 9, 123, 45, "Tích từng phần tử", "16 đặc trưng", True)
node(137, 83, 123, 45, "Ghép và qua ReLU", "32 → 16 → 8", True)
arrow(111, 31, 134, 31)
arrow(111, 105, 134, 105)
for y in [31, 105]:
    line(260, y, 277, y, mid, 1.15)
    line(277, y, 277, 68, mid, 1.15)
arrow(277, 68, 291, 68)
node(294, 45, 72, 46, "Ghép", "24 chiều")
arrow(366, 68, 384, 68)
node(387, 45, 71, 46, "Tuyến tính", "1 điểm", True)
fig.save()
start("khoang-tin-cay", 153)


def axis(d):
    return 142 + 3710 * d


for t in [-0.01, 0, 0.01, 0.02, 0.03, 0.04, 0.05, 0.06, 0.07]:
    x = axis(t)
    line(x, 19, x, 119, mid if t == 0 else light, 1.2 if t == 0 else 0.6)
    label(x, 132, f"{t:.2f}".replace(".", ",").replace("-", "−"), 8.8, "R", mid, "c")
label(143, 10, "0", 9, "B", mid, "c")
for i, (a, b, l, h) in enumerate(
    [
        ("Phổ biến", 0.056521, 0.045173, 0.069103),
        ("ALS", 0.018474, 0.005010, 0.032479),
        ("NeuMF", 0.011571, -0.001805, 0.025559),
    ]
):
    col = green if l > 0 else ochre
    y = 35 + 34 * i
    label(80, y + 3, a, 10, "B", dark, "r")
    line(axis(l), y, axis(h), y, col, 2.2)
    for d in (l, h):
        line(axis(d), y - 4, axis(d), y + 4, col, 1.2)
    fig.setFillColor(c(col))
    fig.circle(axis(b), H - y, 4.4, fill=1, stroke=0)
    label(axis(b), y - 9, f"{b:.5f}".replace(".", ","), 9.4, "B", col, "c")
label(
    253,
    150,
    "NDCG@10 của Item-kNN trừ NDCG@10 của phương pháp đối chứng",
    9.5,
    "R",
    dark,
    "c",
)
fig.save()
start("ung-vien", 145)
for i, (n, t, co) in enumerate(
    [
        (94095, "Cặp cần dự đoán", dark),
        (60761, "Bài đã có người nghe", blue),
        (45962, "Bài có điểm dương", green),
        (401, "Bài trúng Top-10", ochre),
    ]
):
    y = 7 + i * 35
    label(116, y + 12, t, 10, "R", dark, "r")
    box(126, y, 272 * n / 94095, 16, co)
    label(452, y + 12, f"{n:,}".replace(",", "."), 11, "B", co, "r")
    if i < 3:
        label(
            128,
            y + 28,
            [
                "Loại 33.334 cặp thuộc bài lạnh",
                "14.799 cặp thiếu liên kết với lịch sử",
                "45.561 cặp nằm ngoài mười vị trí đầu",
            ][i],
            9,
            "R",
            mid,
        )
fig.save()
start("kien-truc", 141)
node(1, 3, 127, 45, "Lịch sử nghe", "Chia theo thời gian")
node(1, 88, 127, 45, "Thông tin bài hát", "Mã, tên, thể loại")
node(159, 3, 144, 45, "Huấn luyện và kiểm thử", "Item-kNN, đặc trưng", True)
node(159, 88, 144, 45, "Dịch vụ FastAPI", "Lọc, xếp hạng, giải thích", True)
node(333, 3, 125, 45, "Báo cáo thực nghiệm", "Chỉ số và khoảng tin cậy")
node(333, 88, 125, 45, "Ứng dụng Next.js", "Chọn bài và xem Top-10")
for y in (25, 110):
    arrow(128, y, 156, y)
    arrow(303, y, 330, y)
arrow(230, 48, 230, 85)
label(237, 71, "Ma trận đã học", 9, "R", mid)
fig.save()
