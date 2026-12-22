# -*- coding: utf-8 -*-
"""补做本批（象牙金圣殿长笛）的标题 + 封面：锁定本批会话 URL 关键字，避免串批（坑㊽）。"""
import sys
sys.path.insert(0, r"C:\Users\Administrator\.workbuddy\skills\zodiac-wallpaper-pipeline\scripts")
import auto_gen as ag                          # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

WANT = "6ab8f81b"          # 本批第 2 批生成会话（含 12 张中第 2 批的上下文 + 参考图）
BATCH = r"F:\WorkBuddyAssets\12星座壁纸\2026-09-27_象牙金圣殿长笛"

p = sync_playwright().start()
b = p.chromium.connect_over_cdp(ag.CDP)
page = None
for ctx in b.contexts:
    for x in ctx.pages:
        if WANT in (x.url or ""):
            page = x
            break
    if page:
        break
if page is None:
    print("TAB_NOT_FOUND（本批会话 %s 不在浏览器里）" % WANT)
    raise SystemExit(1)
print("会话:", page.url)
page.bring_to_front()
tab = ag.Tab(page)
st = ag.State(BATCH)
ag.phase_4_title_cover(tab, st, BATCH)
print("标题+封面完成")
p.stop()
