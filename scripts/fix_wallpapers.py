# -*- coding: utf-8 -*-
"""把 壁纸/ 下的图等比放大到 1440x3200（先备份原图，不删）。

背景：ChatGPT 网页导出拿到的是「显示尺寸」(841x1870)，比例恰好等于 1440x3200
缩到 58%，所以比例校验和肉眼都会放行 —— 只有量像素才暴露（2026-10-22 事故）。

用法：
  python fix_wallpapers.py <批次目录> [--dry-run]
"""
import os
import sys
import glob
import shutil
import datetime

from PIL import Image

try:
    import wp_config
    W, H = wp_config.dims()
except Exception:
    W, H = 1440, 3200


def fix_one(src, dst):
    im = Image.open(src).convert("RGB")
    w, h = im.size
    if (w, h) == (W, H):
        return "skip"
    # 先按目标宽度等比放大，再按高度中心裁剪（零拉伸）
    nw = W
    nh = int(round(h * (float(W) / w)))
    im2 = im.resize((nw, nh), Image.LANCZOS)
    if nh > H:
        top = (nh - H) // 2
        im2 = im2.crop((0, top, W, top + H))
    elif nh < H:
        canvas = Image.new("RGB", (W, H))
        canvas.paste(im2, (0, 0))
        im2 = canvas
    im2.save(dst, "PNG")
    return "%dx%d -> %dx%d" % (w, h, W, H)


def main():
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    batch = sys.argv[1]
    dry = "--dry-run" in sys.argv
    d = os.path.join(batch, "壁纸")
    files = sorted(glob.glob(os.path.join(d, "*.png")))
    if not files:
        raise SystemExit("没有找到 %s/*.png" % d)
    stamp = datetime.date.today().isoformat()
    bk = os.path.join(batch, "_清理暂存_%s" % stamp, "_before_fix")
    os.makedirs(bk, exist_ok=True)
    for f in files:
        dst = os.path.join(bk, os.path.basename(f))
        if not os.path.exists(dst):
            shutil.copy2(f, dst)
        if dry:
            im = Image.open(f)
            print("  [dry] %-30s %sx%s" % (os.path.basename(f), im.width, im.height))
            continue
        r = fix_one(f, f)
        print("  %-30s %s" % (os.path.basename(f), r))
    print("备份目录：%s" % bk)


if __name__ == "__main__":
    main()
