# -*- coding: utf-8 -*-
"""生肖批次 · 封面 5 张拼贴（路径写死，规避中文 argv）。"""
import runpy
import sys

HERE = r"C:\Users\Administrator\.workbuddy\skills\zodiac-wallpaper-pipeline\scripts"
BATCH = r"F:\WorkBuddyAssets\12生肖壁纸\2026-11-24_花瓣云端"

sys.argv = ["mk_cover_collage.py", BATCH, BATCH + r"\封面\wechat_cover.png",
            "11", "04", "08", "09", "12"]
runpy.run_path(HERE + r"\mk_cover_collage.py", run_name="__main__")
