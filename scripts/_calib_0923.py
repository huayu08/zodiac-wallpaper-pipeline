# -*- coding: utf-8 -*-
"""本批命名校准（Step 5b，已逐张肉眼核对真实星座后落盘）。

核对依据（肉眼识别标志）：
  01 白羊=螺旋羊角 / 02 金牛=牛角冠+白牛 / 03 双子=蝴蝶+双镜（双重意象）
  04 巨蟹=满月+贝壳+海水 / 05 狮子=太阳金冠+金狮头 / 06 处女=麦穗+白百合
  07 天秤=金色天平+满月 / 08 天蝎=蝎尾+暗红玫瑰 / 09 射手=弓箭
  10 摩羯=山羊角+雪山岩 / 11 水瓶=宝瓶倒星流 / 12 双鱼=锦鲤+贝壳+月
路径写死（坑⑲）。
"""
import os
import glob
import shutil

BATCH = r"F:\WorkBuddyAssets\12星座壁纸\2026-09-23_暗夜红玫银棘"
DIAG = os.path.join(BATCH, "_diag")
WALL = os.path.join(BATCH, "壁纸")
RAW = os.path.join(BATCH, "fetched_raw")
EXTRA = os.path.join(BATCH, "_多余_b1重复版")

MAP = [
    (1, "白羊座", "02_blk0_", "螺旋羊角"),
    (2, "金牛座", "03_blk0_", "牛角冠 + 白牛"),
    (3, "双子座", "04_blk0_", "蝴蝶 + 双圆镜（双重意象）"),
    (4, "巨蟹座", "05_blk0_", "满月 + 贝壳珍珠 + 海水"),
    (5, "狮子座", "06_blk0_", "太阳金冠 + 金狮头"),
    (6, "处女座", "07_blk0_", "麦穗 + 白百合"),
    (7, "天秤座", "14_blk2_", "金色天平（双手托盘）+ 满月"),
    (8, "天蝎座", "15_blk2_", "蝎尾尖刺 + 暗红玫瑰"),
    (9, "射手座", "16_blk2_", "弓箭"),
    (10, "摩羯座", "17_blk2_", "山羊角 + 雪山岩"),
    (11, "水瓶座", "18_blk2_", "宝瓶倾倒星流"),
    (12, "双鱼座", "19_blk2_", "锦鲤 + 贝壳 + 满月"),
]

os.makedirs(WALL, exist_ok=True)
os.makedirs(RAW, exist_ok=True)
os.makedirs(EXTRA, exist_ok=True)

# 1) 旧的 b1_*（= blk1 重复版）移入 _多余_ 隔离留底（不删）
old = sorted(glob.glob(os.path.join(RAW, "b1_*.png")))
for f in old:
    shutil.move(f, os.path.join(EXTRA, os.path.basename(f)))
print("隔离旧 b1（blk1 重复版）：%d 张 → %s" % (len(old), EXTRA))

rows = []
for idx, sign, prefix, mark in MAP:
    src = glob.glob(os.path.join(DIAG, prefix + "*.png"))
    if len(src) != 1:
        raise SystemExit("❌ %s 匹配到 %d 个文件" % (prefix, len(src)))
    src = src[0]
    dst = os.path.join(WALL, "zodiac_%02d_%s.png" % (idx, sign))
    shutil.copy2(src, dst)
    # fetched_raw 与 auto_gen 的 phase_3 约定保持一致
    pre = "b1" if idx <= 6 else "b2"
    n = idx if idx <= 6 else idx - 6
    shutil.copy2(src, os.path.join(RAW, "%s_%02d.png" % (pre, n)))
    rows.append((idx, sign, mark, os.path.basename(src)))
    print("  %02d %s ← %s  %s" % (idx, sign, os.path.basename(src), mark))

# 2) 命名对照表
lines = ["# 00_命名对照表（2026-09-23 暗夜红玫银棘）", "",
         "风格：黑底 + 猩红玫瑰 + 白水晶荆棘冠 + 银链（哥特梦幻）", "",
         "| 序号 | 星座 | 肉眼识别标志 | 源文件（_diag） |", "|---|---|---|---|"]
for idx, sign, mark, srcname in rows:
    lines.append("| %02d | %s | %s | %s |" % (idx, sign, mark, srcname))
lines += ["", "## 本批生成实况", "",
          "- GPT 出图 18 张竖图：blk0（主Prompt后 6 张）= 白羊~处女；"
          "blk1（第1批触发后 6 张）= 与 blk0 同星座的第二版（重复）；blk2（第2批触发后 6 张）= 天秤~双鱼。",
          "- 采用 blk0（前 6）+ blk2（后 6）共 12 张；blk1 六张已隔离到 `_多余_b1重复版/` 留底。",
          "- 尺寸：全部 841×1870（比例 0.45，9:20 竖版）。"]
with open(os.path.join(BATCH, "00_命名对照表.md"), "w", encoding="utf-8") as f:
    f.write("\n".join(lines) + "\n")
print("\n已写 00_命名对照表.md；壁纸/ 现有 %d 张" % len(glob.glob(os.path.join(WALL, "*.png"))))
