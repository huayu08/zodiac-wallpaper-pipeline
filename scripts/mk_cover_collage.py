# -*- coding: utf-8 -*-
"""封面拼图：把本批 5 张竖版壁纸并排拼成一张 2.35:1 的公众号封面。

几何照 2026-10-30 老板给的参考图（1920x825 / 白底 / 5 张 / 圆角）：
  左右边距 3.96%   图间隙 2.29%   单张高 90.8%(参考) -> 本脚本按 0.45 比例定宽后垂直居中
用法：
  python mk_cover_collage.py <批次目录> <输出路径> 01 04 05 07 09
"""
import sys, os, glob
from PIL import Image, ImageDraw

W_OUT = 1916
H_OUT = 815
PAD_RATIO = 0.0396      # 左右边距
GAP_RATIO = 0.0229      # 图间距
RADIUS = 14             # 圆角半径
BG = (255, 255, 255)
SS = 4                  # 圆角遮罩超采样倍数


def rounded_mask(w, h, r):
    m = Image.new("L", (w * SS, h * SS), 0)
    d = ImageDraw.Draw(m)
    d.rounded_rectangle([0, 0, w * SS - 1, h * SS - 1], radius=r * SS, fill=255)
    return m.resize((w, h), Image.LANCZOS)


def cover_fit(im, tw, th):
    """等比缩放并居中裁切到 tw x th（不拉伸变形）"""
    sw, sh = im.size
    s = max(tw / sw, th / sh)
    im = im.resize((max(tw, int(round(sw * s))), max(th, int(round(sh * s)))), Image.LANCZOS)
    l = (im.width - tw) // 2
    t = (im.height - th) // 2
    return im.crop((l, t, l + tw, t + th))


def main():
    batch, out = sys.argv[1], sys.argv[2]
    names = sys.argv[3:8]
    if len(names) != 5:
        print("need exactly 5 image indices"); return 2

    pad = int(round(W_OUT * PAD_RATIO))
    gap = int(round(W_OUT * GAP_RATIO))
    cw = (W_OUT - 2 * pad - 4 * gap) // 5
    ch = int(round(cw / 0.45))
    if ch > H_OUT:
        ch = H_OUT
        cw = int(round(ch * 0.45))
    y = (H_OUT - ch) // 2
    mask = rounded_mask(cw, ch, RADIUS)

    # 批次图名前缀：默认 zodiac（壁纸文件名规范 zodiac_01~12），可用环境变量 TOPIC_PREFIX 覆盖
    prefix = (os.environ.get("TOPIC_PREFIX") or "zodiac").strip()
    canvas = Image.new("RGB", (W_OUT, H_OUT), BG)
    for i, nm in enumerate(names):
        # 壁纸文件名可能是 zodiac_01.png 或 zodiac_01_白羊座.png，用 glob 兜底匹配
        pat = os.path.join(batch, "壁纸", "%s_%s_*.png" % (prefix, nm))
        matches = sorted(glob.glob(pat))
        src = matches[0] if matches else os.path.join(batch, "壁纸", "%s_%s.png" % (prefix, nm))
        im = Image.open(src).convert("RGB")
        tile = cover_fit(im, cw, ch)
        x = pad + i * (cw + gap)
        canvas.paste(tile, (x, y), mask)
        print("tile %s -> x=%d y=%d %dx%d" % (nm, x, y, cw, ch))

    canvas.save(out, quality=95)
    print("SAVED %s %s ratio=%.4f" % (out, canvas.size, W_OUT / H_OUT))
    print("geometry: pad=%d gap=%d cell=%dx%d vtop=%d" % (pad, gap, cw, ch, y))
    return 0


if __name__ == "__main__":
    sys.exit(main())
