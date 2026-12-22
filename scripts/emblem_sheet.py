# -*- coding: utf-8 -*-
"""裁剪每组壁纸的指定纵向区间，拼成大图，用于肉眼识别星座纹章 / 道具（坑⑯/㉘c）。

比整图缩略图靠谱得多：星座纹章（羊角 / 天平 / 狮子头 / 宝瓶…）集中在画面**顶部**，
360×800 的缩略图里根本看不清，必须按比例裁「顶部 48%」再放大。

用法：
  python emblem_sheet.py <图片目录> <输出png> [crop] [y0] [cols]
    crop = 裁切高度占全图比例（默认 0.48）；y0 = 起裁纵向位置（默认 0，取顶部）
    y0=0.5 crop=0.5 → 看下半身（道具 / 鞋履）；y0=0 crop=0.48 → 看顶部纹章
  只收比例 0.30~0.65 的竖版 p_*.png / zodiac_*.png。
"""
import os
import sys
import glob
from PIL import Image, ImageDraw

SRC, OUT = sys.argv[1], sys.argv[2]
CROP = float(sys.argv[3]) if len(sys.argv) > 3 else 0.48
Y0 = float(sys.argv[4]) if len(sys.argv) > 4 else 0.0
COLS = int(sys.argv[5]) if len(sys.argv) > 5 else 3
W = 620

files = sorted(glob.glob(os.path.join(SRC, "p_*.png")) or glob.glob(os.path.join(SRC, "*.png")))
picked = []
for f in files:
    im = Image.open(f)
    w, h = im.size
    if h and 0.30 <= w / h <= 0.65:
        picked.append((f, im.convert("RGB")))
if not picked:
    print("没有竖版图")
    raise SystemExit(1)

crops = []
for f, im in picked:
    w, h = im.size
    top = int(h * Y0)
    im2 = im.crop((0, top, w, min(h, top + int(h * CROP))))
    nh = max(1, int(im2.size[1] * W / im2.size[0]))
    crops.append((os.path.basename(f), im2.resize((W, nh), Image.LANCZOS)))

rows = (len(crops) + COLS - 1) // COLS
rh = max(c[1].size[1] for c in crops)
GAP = 16
sheet = Image.new("RGB", (COLS * W + (COLS + 1) * GAP, rows * rh + (rows + 1) * GAP), (255, 255, 255))
d = ImageDraw.Draw(sheet)
for i, (n, t) in enumerate(crops):
    r, c = divmod(i, COLS)
    x = GAP + c * (W + GAP)
    y = GAP + r * (rh + GAP)
    sheet.paste(t, (x, y))
    d.text((x + 8, y + 6), "[%d] %s" % (i + 1, n), fill=(255, 0, 0))
sheet.save(OUT)
print("EMBLEM_SHEET", OUT, sheet.size, len(crops))
