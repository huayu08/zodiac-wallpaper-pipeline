# -*- coding: utf-8 -*-
"""排障：测 ChatGPT 后端接口可达性（判定「正在加载聊天」卡死是网络/代理问题还是账号问题）。"""
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"
URLS = [
    "https://chatgpt.com/api/auth/session",
    "https://chatgpt.com/backend-api/me",
    "https://chatgpt.com/backend-api/conversations?offset=0&limit=3",
]

p = sync_playwright().start()
b = p.chromium.connect_over_cdp(CDP)
ctx = b.contexts[0]
pg = ctx.new_page()
pg.bring_to_front()
for u in URLS:
    try:
        r = pg.goto(u, wait_until="domcontentloaded", timeout=45000)
        body = pg.inner_text("body")[:300].replace("\n", " ")
        print("%-58s -> HTTP %s | %s" % (u.split("chatgpt.com")[1][:56], r.status if r else "?", body))
    except Exception as e:
        print("%-58s -> ERR %s" % (u.split("chatgpt.com")[1][:56], str(e).splitlines()[0][:120]))
pg.close()
p.stop()
