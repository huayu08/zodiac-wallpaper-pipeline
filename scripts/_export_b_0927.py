# -*- coding: utf-8 -*-
"""导出当前会话「最后一条 user 之后」的合格竖图到 fetched_raw（复用生产导出逻辑）。"""
import os
import sys
sys.path.insert(0, r"C:\Users\Administrator\.workbuddy\skills\zodiac-wallpaper-pipeline\scripts")
import auto_gen as ag                          # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

BATCH = r"F:\WorkBuddyAssets\12星座壁纸\2026-09-27_粉晶蝶翼冰纱"
PREFIX = sys.argv[1] if len(sys.argv) > 1 else "b1"
EXPECT = int(sys.argv[2]) if len(sys.argv) > 2 else 6
raw = os.path.join(BATCH, "fetched_raw")
os.makedirs(raw, exist_ok=True)

p = sync_playwright().start()
b = p.chromium.connect_over_cdp(ag.CDP)
page = None
for ctx in b.contexts:
    for x in ctx.pages:
        if "chatgpt.com" in (x.url or "").lower() and "/c/" in (x.url or ""):
            page = x
            break
    if page:
        break
if page is None:
    print("NO_SESSION_PAGE")
    raise SystemExit(1)
print("会话:", page.url)
page.bring_to_front()
tab = ag.Tab(page)
tab.export_wallpapers_after_last(raw, PREFIX, expect=EXPECT)
print("导出完成")
p.stop()
