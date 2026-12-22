# -*- coding: utf-8 -*-
"""生肖批次 · 尺寸修复 + 规格体检（路径写死，规避中文 argv 坑⑲）。"""
import runpy
import sys

HERE = r"C:\Users\Administrator\.workbuddy\skills\zodiac-wallpaper-pipeline\scripts"
BATCH = r"F:\WorkBuddyAssets\12生肖壁纸\2026-11-24_花瓣云端"

mode = sys.argv[1] if len(sys.argv) > 1 else "check"
script = "fix_wallpapers.py" if mode == "fix" else "vspec.py"
sys.argv = [script, BATCH]
runpy.run_path(HERE + "\\" + script, run_name="__main__")
