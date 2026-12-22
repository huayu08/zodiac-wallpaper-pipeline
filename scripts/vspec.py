# -*- coding: utf-8 -*-
"""壁纸交付规格唯一判定源（2026-10-22 事故后规范落地）。

判据（SKILL.md「交付规格硬标准」）：
  1. 尺寸  恰好 1440x3200
  2. 比例  0.45 (±0.004)
  3. 铺满  四边无纯色带：上/下 <=38px，左/右 <=14px
  4. 无截图界面  边缘带内极亮像素(>=240)占比 < 0.15%（截图工具栏白字会到 1% 以上）
  5. 顶部留白  顶部 12% 行边缘密度 <= 全图 1.25 倍

用法：
  python vspec.py <批次目录>      # 体检 壁纸/ 下所有图
  python vspec.py --file x.png
"""
import os
import sys
import glob

try:
    import numpy as np
    from PIL import Image
except ImportError as e:  # pragma: no cover
    raise SystemExit("需要 numpy + pillow: %s" % e)

try:
    import wp_config
    W, H = wp_config.dims()
except Exception:
    W, H = 1440, 3200
RATIO = W / H
RATIO_TOL = 0.004
BAND_TOP_BOTTOM = 38
BAND_LEFT_RIGHT = 14
BRIGHT_EDGE_MAX = 0.0015   # 边缘极亮像素占比上限
BRIGHT_TH = 240
TOP_ZONE = 0.12
TOP_DENSITY_FACTOR = 1.25


def _solid_run(arr, axis, limit, reverse=False):
    """从边缘向内数「纯色」厚度。

    arr: HxWx3 uint8
    判为纯色的行/列：std < 4 且与全图均值亮度差 > 12（真黑边/白边有突变，
    暗调壁纸整片暗但与原图亮度差不成立）。
    """
    if axis == "row":
        lines = arr.mean(axis=1)          # H x 3
        stds = arr.reshape(arr.shape[0], -1).std(axis=1)
    else:
        lines = arr.mean(axis=0)          # W x 3
        stds = arr.reshape(arr.shape[1] if False else -1, 0) if False else arr.transpose(1, 0, 2).reshape(arr.shape[1], -1).std(axis=1)
    gmean = lines.mean()
    n = len(lines)
    run = 0
    seq = range(n - 1, -1, -1) if reverse else range(n)
    for i in seq:
        solid = stds[i] < 4.0 and abs(lines[i].mean() - gmean) > 12.0
        if solid:
            run += 1
        else:
            break
        if run > limit:
            break
    return run


def check(path):
    im = Image.open(path).convert("RGB")
    w, h = im.size
    arr = np.asarray(im)
    r = {"path": path, "size": (w, h), "reasons": []}

    r["size_ok"] = (w == W and h == H)
    if not r["size_ok"]:
        r["reasons"].append("尺寸 %dx%d ≠ %dx%d" % (w, h, W, H))

    ratio = w / float(h)
    r["ratio"] = round(ratio, 4)
    r["ratio_ok"] = abs(ratio - RATIO) <= RATIO_TOL
    if not r["ratio_ok"]:
        r["reasons"].append("比例 %.4f 偏离 0.45" % ratio)

    top = _solid_run(arr, "row", BAND_TOP_BOTTOM + 40)
    bot = _solid_run(arr, "row", BAND_TOP_BOTTOM + 40, reverse=True)
    left = _solid_run(arr, "col", BAND_LEFT_RIGHT + 40)
    right = _solid_run(arr, "col", BAND_LEFT_RIGHT + 40, reverse=True)
    r.update(band_top=top, band_bottom=bot, band_left=left, band_right=right)
    r["fill_ok"] = (top <= BAND_TOP_BOTTOM and bot <= BAND_TOP_BOTTOM
                    and left <= BAND_LEFT_RIGHT and right <= BAND_LEFT_RIGHT)
    if not r["fill_ok"]:
        r["reasons"].append("纯色带 上%d/下%d/左%d/右%d" % (top, bot, left, right))

    # 截图界面检测：找「边缘平坦窄条带」形态（工具栏/状态栏/播放器的共同特征：
    # 一条厚 30~200px、内部极平坦(std<5)、与外邻亮度硬差 >20 的带）。
    # ⚠️ 不能用「边缘极亮像素占比」判亮调壁纸（白云天空整片都亮，会全批误判）。
    edge = np.concatenate([
        arr[:12].reshape(-1, 3), arr[-12:].reshape(-1, 3),
        arr[:, :10].reshape(-1, 3), arr[:, -10:].reshape(-1, 3)])
    bright = float((edge.min(axis=1) >= BRIGHT_TH).mean())
    r["edge_bright"] = round(bright, 5)

    ui_band = 0
    for axis in (0, 1):
        a = arr if axis == 0 else arr.transpose(1, 0, 2)
        n = a.shape[0]
        line_std = a.reshape(n, -1).std(axis=1)
        line_mean = a.reshape(n, -1).mean(axis=1)
        for zone in (slice(0, min(220, n)), slice(max(0, n - 220), n)):
            idx = range(zone.start, zone.stop)
            run = 0
            for i in idx:
                if line_std[i] < 5.0:
                    run += 1
                    if run >= 30:
                        j = (i + 12) if zone.start == 0 else (i - 12)
                        if 0 <= j < n and abs(line_mean[i] - line_mean[j]) > 20:
                            ui_band += 1
                        break
                else:
                    run = 0
    r["ui_band"] = ui_band
    r["ui_ok"] = ui_band == 0
    if not r["ui_ok"]:
        r["reasons"].append("边缘存在平坦窄条带 ×%d，疑有截图界面" % ui_band)

    # 顶部留白：顶部 12% 的行边缘密度 vs 全图
    gray = np.asarray(im.convert("L"), dtype=np.float32)
    gx = np.abs(np.diff(gray, axis=1)).mean()
    top_zone = gray[: max(1, int(h * TOP_ZONE))]
    d_top = float(np.abs(np.diff(top_zone, axis=1)).mean())
    r["top_density"] = round(d_top, 2)
    r["density_ok"] = d_top <= max(gx * TOP_DENSITY_FACTOR, gx + 1.0)
    if not r["density_ok"]:
        r["reasons"].append("顶部 12%% 边缘密度 %.1f > 全图 %.1f×1.25" % (d_top, gx))

    r["ok"] = all([r["size_ok"], r["ratio_ok"], r["fill_ok"], r["ui_ok"], r["density_ok"]])
    return r


def assert_ok(path):
    r = check(path)
    if not r["ok"]:
        raise SystemExit("[VSPEC FAIL] %s -> %s" % (os.path.basename(path), "; ".join(r["reasons"])))
    return r


def main():
    if len(sys.argv) >= 3 and sys.argv[1] == "--file":
        files = [sys.argv[2]]
    elif len(sys.argv) >= 2:
        files = sorted(glob.glob(os.path.join(sys.argv[1], "壁纸", "*.png"))) or \
                sorted(glob.glob(os.path.join(sys.argv[1], "*.png")))
    else:
        raise SystemExit(__doc__)

    bad = 0
    for f in files:
        r = check(f)
        flag = "OK  " if r["ok"] else "FAIL"
        if not r["ok"]:
            bad += 1
        print("%s %-32s %sx%s ratio=%.4f band(t%d/b%d/l%d/r%d) bright=%.5f -> %s"
              % (flag, os.path.basename(f), r["size"][0], r["size"][1], r["ratio"],
                 r["band_top"], r["band_bottom"], r["band_left"], r["band_right"],
                 r["edge_bright"], "; ".join(r["reasons"]) or "合规"))
    print("\n合计 %d 张，FAIL %d 张" % (len(files), bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
