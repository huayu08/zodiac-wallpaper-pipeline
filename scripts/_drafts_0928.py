# -*- coding: utf-8 -*-
"""2026-09-28 只读：列出草稿箱卡片完整标题 + 时间，确认本批无重复。"""
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"
TARGET = "十二星座都戴上本命星徽了"

JS = r"""() => {
  const cards = [...document.querySelectorAll('.weui-desktop-media')];
  const list = cards.map(c => {
    const t = c.querySelector('.weui-desktop-media__title, .appmsg-title, h4');
    const time = c.querySelector('.weui-desktop-media__time, .weui-desktop-media__info');
    return {title: (t ? t.innerText : '').trim().replace(/\s+/g, ' '),
            time: (time ? time.innerText : '').trim().replace(/\s+/g, ' ')};
  });
  const body = (document.body.innerText || '').replace(/\s+/g, ' ');
  return {cards: list, body: body.slice(0, 2500), links: document.querySelectorAll('a[href*="appmsgid"]').length};
}"""

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp(CDP)
    found = 0
    for c in b.contexts:
        for pg in c.pages:
            if "appmsg_list" not in (pg.url or ""):
                continue
            try:
                pg.reload(wait_until="domcontentloaded", timeout=30000)
                pg.wait_for_timeout(3500)
                r = pg.evaluate(JS)
            except Exception as e:
                print("读取失败: %s" % e)
                continue
            print("草稿箱卡片数:", len(r["cards"]), "| 链接数:", r["links"])
            for i, cd in enumerate(r["cards"]):
                hit = "  <<< 本批" if TARGET[:8] in cd["title"] else ""
                if hit:
                    found += 1
                print("  [%d] %s | %s%s" % (i, cd["title"][:60], cd["time"][:30], hit))
            print("--- 页面文本前 1200 字 ---")
            print(r["body"][:1200])
            break
        else:
            continue
        break
    print("本批标题出现次数:", found)
