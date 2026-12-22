# -*- coding: utf-8 -*-
"""等第 2 批出满 6 张（新版 turn 判定）并导出 b2；同时清掉上次误判导出的副本。"""
import os
import sys
sys.path.insert(0, r"C:\Users\Administrator\.workbuddy\skills\zodiac-wallpaper-pipeline\scripts")
import auto_gen as ag                          # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

BATCH = r"F:\WorkBuddyAssets\12星座壁纸\2026-09-27_粉晶蝶翼冰纱"
raw = os.path.join(BATCH, "fetched_raw")
stale = os.path.join(BATCH, "_清理暂存_2026-09-27")
os.makedirs(stale, exist_ok=True)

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

tab.wait_n_wallpapers(6, timeout=900, label="第2批")

# 先把上次误判的 b2 移走留底，再重新导出
for i in range(1, 7):
    f = os.path.join(raw, "b2_%02d.png" % i)
    if os.path.exists(f):
        os.replace(f, os.path.join(stale, "误判b2_%02d.png" % i))
print("旧 b2 已移入 _清理暂存_2026-09-27")

tab.export_wallpapers_after_last(raw, "b2", expect=6)
print("第 2 批导出完成")
p.stop()
