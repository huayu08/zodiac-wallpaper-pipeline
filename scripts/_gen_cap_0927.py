# -*- coding: utf-8 -*-
"""补图：第 2 批缺摩羯座，在原会话单独补 1 张（禁止拼图），导出为 cap_01。"""
import os
import sys
sys.path.insert(0, r"C:\Users\Administrator\.workbuddy\skills\zodiac-wallpaper-pipeline\scripts")
import auto_gen as ag                          # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

BATCH = r"F:\WorkBuddyAssets\12星座壁纸\2026-09-27_粉晶蝶翼冰纱"
raw = os.path.join(BATCH, "fetched_raw")

MSG = ("上面第 2 批只成功输出了 5 张（天秤座、天蝎座、射手座、水瓶座、双鱼座），还缺**摩羯座**。"
       "请严格沿用前 12 张完全一致的统一画风（星辉神殿、水晶花冠、白纱薄裙、梦幻光晕），"
       "**只生成 1 张摩羯座独立图片**：星座象征物 = 山羊角冠 + 雪山冰川 + 星辉权杖，"
       "竖版 9:20，画面铺满无黑边，顶部预留锁屏时间空间，无文字/无Logo/无水印，"
       "只出现一位成年角色且五官手指正常。"
       "**严禁拼图、严禁多宫格、严禁一次输出多张**，只输出这一张竖版独立图片。")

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

tab.send_text(MSG, "补摩羯座")
tab.wait_n_wallpapers(1, timeout=600, label="补摩羯")
tab.export_wallpapers_after_last(raw, "cap", expect=1)
print("补图完成")
p.stop()
