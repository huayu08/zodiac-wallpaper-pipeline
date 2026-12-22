# -*- coding: utf-8 -*-
"""2026-10-20 会话接管：发一条消息（走 auto_gen.Tab.send_text，真实粘贴+真实发送按钮）。
用法: python _snd_1020.py <会话key> <msg.txt>
"""
import sys, os
sys.path.insert(0, r"C:\Users\Administrator\.workbuddy\skills\zodiac-wallpaper-pipeline\scripts")
import auto_gen as ag
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"
KEY = sys.argv[1]
MSG = open(sys.argv[2], encoding="utf-8").read().strip()
print("MSG_LEN", len(MSG), flush=True)

with sync_playwright() as pw:
    b = pw.chromium.connect_over_cdp(CDP)
    pg = None
    for c in b.contexts:
        for x in c.pages:
            if KEY in x.url:
                pg = x
    if not pg:
        print("NO PAGE", KEY); raise SystemExit(1)
    pg.bring_to_front()
    tab = ag.Tab(pg)
    print("URL", pg.url, flush=True)
    tab.wait_idle() if hasattr(tab, "wait_idle") else None
    tab.send_text(MSG, "第2批触发")
    print("SENT_OK", flush=True)
