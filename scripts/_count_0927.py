# -*- coding: utf-8 -*-
"""用生产判定逻辑点数：最后一条 user 之后的合格竖图（验证 blob 适配）。"""
import sys
sys.path.insert(0, r"C:\Users\Administrator\.workbuddy\skills\zodiac-wallpaper-pipeline\scripts")
import auto_gen as ag                          # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

p = sync_playwright().start()
b = p.chromium.connect_over_cdp(ag.CDP)
for ctx in b.contexts:
    for x in ctx.pages:
        if "chatgpt.com" not in (x.url or "").lower():
            continue
        print("---- %s" % x.url)
        x.mouse.wheel(0, 6000)
        x.wait_for_timeout(2500)
        r = x.evaluate(ag.JS_AFTER_LAST_USER)
        wall, other = [], []
        for it in r["all"]:
            ok = (0.30 <= it["r"] <= 0.65) and not it["inUser"]
            (wall if ok else other).append(it)
            print("   %-46s %4dx%-5d r=%.2f inUser=%s %s"
                  % (it["id"][:44], it["w"], it["h"], it["r"], it["inUser"],
                     "✅壁纸" if ok else "（非壁纸）"))
        print("   合格竖图 = %d 张" % len(wall))
p.stop()
