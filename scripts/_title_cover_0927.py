# -*- coding: utf-8 -*-
"""在原生成会话里跑「标题 + 封面」（复用生产函数 phase_4_title_cover）。"""
import sys
sys.path.insert(0, r"C:\Users\Administrator\.workbuddy\skills\zodiac-wallpaper-pipeline\scripts")
import auto_gen as ag                          # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

BATCH = r"F:\WorkBuddyAssets\12星座壁纸\2026-09-27_粉晶蝶翼冰纱"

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
st = ag.State(BATCH)
ag.phase_4_title_cover(tab, st, BATCH)
print("标题+封面完成")
p.stop()
