# -*- coding: utf-8 -*-
"""手动导入模式：不依赖 ChatGPT —— 你在任意工具里生成的图，走统一的 质检 → 命名 → 对照表。

适用：用豆包 / 即梦 / Midjourney / SD 等出图，或手头已经有成图的人。

用法（在 scripts/ 目录下）：
  python manual_ingest.py                      # 自动找 assets_root 下最新批次，读 批次/壁纸/ 里的图
  python manual_ingest.py --batch "F:\\WorkBuddyAssets\\12星座壁纸\\2026-12-23_xxx"
  python manual_ingest.py --from "D:\\我的图"   # 从外部目录导入（复制到 批次/壁纸/）
  python manual_ingest.py --dry-run            # 只体检，不复制不改名

判定标准来自 vspec.check（尺寸 / 比例 / 铺满 / 无截图界面 / 顶部留白）。
"""
import os
import re
import sys
import glob
import shutil
import argparse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import wp_config
import vspec

EXTS = (".png", ".jpg", ".jpeg", ".webp")


def natkey(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]


def latest_batch(root):
    cands = [d for d in glob.glob(os.path.join(root, "*"))
             if os.path.isdir(d) and not os.path.basename(d).startswith("_")]
    # 优先含 reference_image.jpg 的批次，再按修改时间取最新
    withref = [d for d in cands if os.path.exists(os.path.join(d, "reference_image.jpg"))]
    pool = withref or cands
    if not pool:
        return None
    return max(pool, key=lambda d: os.path.getmtime(d))


def collect_images(src_dir, exclude_prefix=None):
    files = []
    for f in glob.glob(os.path.join(src_dir, "*")):
        if os.path.isfile(f) and f.lower().endswith(EXTS):
            if exclude_prefix and os.path.basename(f).startswith(exclude_prefix):
                # 已经是规范命名的图（zodiac_01_xxx.png 等），跳过重复导入
                continue
            files.append(f)
    return sorted(files, key=lambda p: natkey(os.path.basename(p)))


def main():
    ap = argparse.ArgumentParser(description="手动导入：质检 → 命名 → 对照表")
    ap.add_argument("--batch", default=None, help="批次目录（默认 assets_root 下最新）")
    ap.add_argument("--from", dest="from_dir", default=None, help="外部成图目录（不传则读 批次/壁纸/）")
    ap.add_argument("--dry-run", action="store_true", help="只体检不落盘")
    args = ap.parse_args()

    prof = wp_config.load_profile()
    root = wp_config.assets_root(prof)
    items = wp_config.items(prof)
    prefix = wp_config.file_prefix(prof)
    n = len(items)

    batch = args.batch or latest_batch(root)
    if not batch or not os.path.isdir(batch):
        raise SystemExit("找不到批次目录。请用 --batch 指定，或先在 %s 下建 <日期>_<风格>\\reference_image.jpg" % root)
    wl = os.path.join(batch, "壁纸")
    os.makedirs(wl, exist_ok=True)

    src_dir = args.from_dir or wl
    if not os.path.isdir(src_dir):
        raise SystemExit("图片来源目录不存在：%s" % src_dir)
    imgs = collect_images(src_dir, exclude_prefix=prefix + "_")
    if not imgs:
        done = sorted(glob.glob(os.path.join(wl, prefix + "_*")))
        if done:
            print("✅ 该批次已导入过 %d 张（%s_*.png），无需重复。逐张体检：python vspec.py \"%s\"" % (len(done), prefix, batch))
            return 0
        raise SystemExit("在 %s 里没找到图片（支持 %s）。把成图放进去再跑。" % (src_dir, " / ".join(EXTS)))
    if len(imgs) != n:
        raise SystemExit("找到 %d 张图，但配置是 %d 个条目（%s）。\n"
                         "  · 多/少了图：补齐或删掉多的再跑\n"
                         "  · 条目数不对：改 config/profile.json 的 deliverable.items"
                         % (len(imgs), n, "、".join(items)))

    print("批次：%s" % batch)
    print("来源：%s（%d 张）\n" % (src_dir, len(imgs)))

    # 1) 先全部体检（针对原图）
    print("=== 质检（vspec）===")
    bad = 0
    for i, f in enumerate(imgs, 1):
        r = vspec.check(f)
        flag = "OK  " if r["ok"] else "FAIL"
        if not r["ok"]:
            bad += 1
        print("%s %-28s %sx%s ratio=%.4f -> %s" % (
            flag, os.path.basename(f), r["size"][0], r["size"][1], r["ratio"],
            "; ".join(r["reasons"]) or "合规"))

    if bad:
        print("\n❌ %d / %d 张未通过质检。修正后重新跑（可参考 scripts/fix_wallpapers.py 放大到目标尺寸）。" % (bad, len(imgs)))
        return 1

    if args.dry_run:
        print("\n✅ %d 张全部合规（--dry-run，不落盘）。" % len(imgs))
        return 0

    # 2) 复制/规范命名到 壁纸/<prefix>_%02d_<item>.<ext>
    ext = os.path.splitext(imgs[0])[1].lower() or ".png"
    names = []
    for i, (item, f) in enumerate(zip(items, imgs), 1):
        dst = os.path.join(wl, "%s_%02d_%s%s" % (prefix, i, item, ext))
        if os.path.abspath(f) != os.path.abspath(dst):
            shutil.copy2(f, dst)
        names.append(dst)

    # 3) 写对照表
    tbl = os.path.join(batch, "00_命名对照表.md")
    lines = ["# 命名对照表（%s）" % os.path.basename(batch), "",
             "> 来源：manual_ingest.py（手动导入）｜批次：%s" % os.path.basename(batch),
             "> ⚠️ 请逐张肉眼核对条目是否对得上（导入顺序 = 文件名自然顺序）。", "",
             "| 文件名 | 条目 | 原文件 |", "|---|---|---|"]
    for item, dst, src in zip(items, names, imgs):
        lines.append("| %s | %s | %s |" % (os.path.basename(dst), item, os.path.basename(src)))
    with open(tbl, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    print("\n✅ 全部合规，已命名归位 %d 张 → %s" % (len(names), wl))
    print("   对照表：%s" % tbl)
    print("\n下一步：要发公众号的话，按 SKILL.md 的 Step 5b（肉眼核对）→ Step 6（正文组装）→ Step 7（存稿收尾）走。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
