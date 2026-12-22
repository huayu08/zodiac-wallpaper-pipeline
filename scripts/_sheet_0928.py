# -*- coding: utf-8 -*-
"""2026-09-28 批次：中文路径拼图包装（坑⑲ argv 中文路径会坏 → 路径写死）。"""
import os, sys, runpy

BATCH = r"F:\WorkBuddyAssets\12星座壁纸\2026-09-28_霓虹粉绿咒纹"
SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "emblem_sheet.py")

jobs = [
    ("_sheet_top.png", "0.48", "0.0", "4"),    # 顶部纹章
    ("_sheet_mid.png", "0.40", "0.45", "4"),   # 中部道具/象征物
]
for out, crop, y0, cols in jobs:
    sys.argv = ["emblem_sheet.py", os.path.join(BATCH, "壁纸"),
                os.path.join(BATCH, out), crop, y0, cols]
    print("---- %s ----" % out)
    runpy.run_path(SCRIPT, run_name="__main__")
