"""生成一张用于演示的板类零件图纸（模拟数据，非企业真实图纸）。"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent / "sample_board_part.png"
FONT_CANDIDATES = [
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
    r"C:\Windows\Fonts\simsun.ttc",
]

SCALE = 3.2  # 像素/毫米
MARGIN = 90
BOARD_W, BOARD_H = 200, 150
THICK = 20
HOLE_D = 12
HOLE_XS = (40, 160)
HOLE_YS = (35, 115)
STEP = (55, 40, 50, 40)  # x, y, w, h（台阶）
STEP_DEPTH = 5


def load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in FONT_CANDIDATES:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def main() -> None:
    width = int(BOARD_W * SCALE + MARGIN * 2)
    height = int(BOARD_H * SCALE + MARGIN * 2 + 120)
    img = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(img)

    font = load_font(22)
    small = load_font(18)

    def x(mm: float) -> float:
        return MARGIN + mm * SCALE

    def y(mm: float) -> float:
        return MARGIN + mm * SCALE

    # 板外形
    draw.rectangle([x(0), y(0), x(BOARD_W), y(BOARD_H)], outline="black", width=4)

    # 四个通孔
    r = HOLE_D / 2 * SCALE
    for hx in HOLE_XS:
        for hy in HOLE_YS:
            cx, cy = x(hx), y(hy)
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline="black", width=3)
            draw.line([cx - r * 1.6, cy, cx + r * 1.6, cy], fill="#9ca3af", width=1)
            draw.line([cx, cy - r * 1.6, cx, cy + r * 1.6], fill="#9ca3af", width=1)

    # 台阶轮廓（虚线）
    sx, sy, sw, sh = STEP
    dash = 10
    for start, end in (
        ((x(sx), y(sy)), (x(sx + sw), y(sy))),
        ((x(sx + sw), y(sy)), (x(sx + sw), y(sy + sh))),
        ((x(sx + sw), y(sy + sh)), (x(sx), y(sy + sh))),
        ((x(sx), y(sy + sh)), (x(sx), y(sy))),
    ):
        (x1, y1), (x2, y2) = start, end
        length = max(abs(x2 - x1), abs(y2 - y1))
        steps = int(length // dash) + 1
        for i in range(steps):
            t1, t2 = i / steps, min((i + 0.6) / steps, 1.0)
            draw.line(
                [x1 + (x2 - x1) * t1, y1 + (y2 - y1) * t1, x1 + (x2 - x1) * t2, y1 + (y2 - y1) * t2],
                fill="#374151",
                width=2,
            )

    # 台阶标注
    draw.text((x(sx + 4), y(sy + 4)), f"台阶 {sw}×{sh} 深{STEP_DEPTH}", fill="#111827", font=small)

    # 尺寸线：宽
    yd = y(BOARD_H) + 30
    draw.line([x(0), yd, x(BOARD_W), yd], fill="black", width=2)
    draw.line([x(0), y(BOARD_H), x(0), yd + 8], fill="black", width=1)
    draw.line([x(BOARD_W), y(BOARD_H), x(BOARD_W), yd + 8], fill="black", width=1)
    draw.text((x(BOARD_W / 2) - 40, yd + 6), f"{BOARD_W}", fill="black", font=font)

    # 尺寸线：高
    xd = x(BOARD_W) + 28
    draw.line([xd, y(0), xd, y(BOARD_H)], fill="black", width=2)
    draw.line([x(BOARD_W), y(0), xd + 8, y(0)], fill="black", width=1)
    draw.line([x(BOARD_W), y(BOARD_H), xd + 8, y(BOARD_H)], fill="black", width=1)
    draw.text((xd + 10, y(BOARD_H / 2) - 12), f"{BOARD_H}", fill="black", font=font)

    # 孔标注
    draw.text((x(40) - 60, y(35) - 62), f"4×Ø{HOLE_D} 通孔", fill="#111827", font=small)

    # 标题栏
    ty = y(BOARD_H) + 70
    draw.rectangle([MARGIN, ty, width - MARGIN, ty + 80], outline="black", width=2)
    draw.text((MARGIN + 14, ty + 10), "匠知智造 · 演示图纸（模拟数据）", fill="#111827", font=font)
    draw.text(
        (MARGIN + 14, ty + 42),
        f"板类零件 / 材料：6061铝合金 / 板厚 {THICK} mm / 单位 mm / 比例 1:1",
        fill="#374151",
        font=small,
    )

    img.save(OUT)
    print(f"saved {OUT} ({width}×{height})")


if __name__ == "__main__":
    main()
