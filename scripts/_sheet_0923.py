# -*- coding: utf-8 -*-
"""本批核对拼图：把 _diag 里的图按区块裁上半身、放大横向排列，供肉眼判定星座。

输出 _diag/cmp_blk0_blk1.png（白羊~处女两版对比）与 _diag/cmp_blk2.png（天秤~双鱼）
"""
import os
import glob
import re
from PIL import Image, ImageDraw

BATCH = r"F:\WorkBuddyAssets\12星座壁纸\2026-09-23_暗夜红玫银棘"
D = os.path.join(BATCH, "_diag")


def load(blk):
    fs = glob.glob(os.path.join(D, "*_blk%d_*.png" % blk))
    fs.sort(key=lambda p: int(os.path.basename(p)[:2]))
    return fs


def sheet(files, out, cols=6, tw=240, top_frac=0.55):
    th = int(tw / 0.45 * top_frac)
    rn = (len(files) + cols - 1) // cols
    im = Image.new("RGB", (cols * tw, rn * (th + 22)), (16, 16, 16))
    dr = ImageDraw.Draw(im)
    for i, f in enumerate(files):
        src = Image.open(f).convert("RGB")
        w, h = src.size
        src = src.crop((0, 0, w, int(h * top_frac))).resize((tw, th))
        cx, cy = (i % cols) * tw, (i // cols) * (th + 22)
        im.paste(src, (cx, cy + 22))
        dr.text((cx + 5, cy + 5), os.path.basename(f)[:16], fill=(255, 215, 90))
    im.save(out)
    print("→ %s（%d 张）" % (out, len(files)))


a = load(0) + load(1)
if a:
    sheet(a, os.path.join(D, "cmp_blk0_blk1.png"))
b = load(2)
if b:
    sheet(b, os.path.join(D, "cmp_blk2.png"))
