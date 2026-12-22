"""Paired NDCG deltas from the two evaluation cohorts, including uncertainty."""

import json
import os
from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

root = Path(__file__).resolve().parent
data = json.loads((root / "results/hybrid/results.json").read_text())
for key, env, name in [
    ("R", "REPORT_REGULAR", "Arial.ttf"),
    ("B", "REPORT_BOLD", "Arial Bold.ttf"),
]:
    pdfmetrics.registerFont(
        TTFont(
            key, os.getenv(env, str(Path("/System/Library/Fonts/Supplemental") / name))
        )
    )
fig = Canvas(str(root / "figures/kiem-chung.pdf"), pagesize=(460, 119), invariant=1)
fig.setTitle("Chênh lệch NDCG@10 ghép cặp")
fig.setAuthor("Nhóm 17")
ink = "#173C42"
muted = "#53646E"


def text(x, y, value, color=ink, font="R", size=9, align="left"):
    fig.setFillColor(HexColor(color))
    fig.setFont(font, size)
    {
        "left": fig.drawString,
        "center": fig.drawCentredString,
        "right": fig.drawRightString,
    }[align](x, y, value)


def line(x, y, x1, y1, color, width):
    fig.setLineWidth(width)
    fig.setStrokeColor(HexColor(color))
    fig.line(x, y, x1, y1)


def coord(value):
    return 191 + (value + 0.015) * 3430


text(1, 106, "Đối chứng", font="B")
text(105, 106, "Mẫu", font="B")
text(285, 106, "Chênh lệch NDCG@10", font="B", align="center")
text(458, 106, "Trung bình", font="B", align="right")
line(0, 100, 460, 100, "#B5C9C9", 0.65)
line(0, 60, 460, 60, "#D6E2E2", 0.55)
for tick in [-0.01, 0, 0.01, 0.02, 0.03, 0.04]:
    x = coord(tick)
    line(x, 20, x, 97, muted if tick == 0 else "#DBE5E5", 0.85 if tick == 0 else 0.5)
    text(
        x,
        6,
        ("0" if tick == 0 else f"{tick:.2f}").replace(".", ","),
        muted,
        size=8.7,
        align="center",
    )
for j, (key, label, color) in enumerate(
    [
        ("delta_vs_control", "Xếp lại 80 cây", "#00645B"),
        ("exploratory_lambdarank_vs_binary", "Phân loại nhị phân", "#AA551E"),
    ]
):
    text(1, 77 - 40 * j, label, font="B")
    for p, (name, cohort) in enumerate([("Chính", "primary"), ("Mới", "external")]):
        y = 88 - 40 * j - 17 * p
        row = data[cohort][key]
        text(105, y - 3, f"{name} ({data[cohort]['users']})")
        x1, x2 = coord(row["lower_95"]), coord(row["upper_95"])
        assert 175 < x1 < x2 < 400
        line(x1, y, x2, y, color, 1.5)
        for x in (x1, x2):
            line(x, y - 3, x, y + 3, color, 1.1)
        fig.setFillColor(HexColor(color))
        fig.circle(coord(row["mean"]), y, 3, fill=1, stroke=0)
        text(
            458,
            y - 3,
            f"{row['mean']:+.5f}".replace(".", ","),
            color,
            "B",
            align="right",
        )
fig.save()
