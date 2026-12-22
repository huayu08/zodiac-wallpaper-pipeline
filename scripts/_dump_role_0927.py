# -*- coding: utf-8 -*-
"""dump [data-conversation-role] 的取值与结构（新版消息角色标识）。"""
import sys
sys.path.insert(0, r"C:\Users\Administrator\.workbuddy\skills\zodiac-wallpaper-pipeline\scripts")
import auto_gen as ag                          # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

JS = r"""() => {
  const rows = [];
  document.querySelectorAll('[data-conversation-role]').forEach(e => {
    const imgs = [...e.querySelectorAll('img')].map(i => {
      const s = i.currentSrc || i.src || '';
      return {kind: s.startsWith('blob:') ? 'blob' : (s.startsWith('data:') ? 'data' : (s.includes('estuary') ? 'est' : (s.includes('ecosystem') ? 'eco' : 'other'))),
              w: i.naturalWidth, h: i.naturalHeight, alt: i.getAttribute('alt') || ''};
    });
    rows.push({role: e.getAttribute('data-conversation-role'),
               dir: e.getAttribute('data-turn-key') || '',
               txt: (e.innerText || '').replace(/\s+/g, ' ').slice(0, 60),
               nImg: imgs.length, imgs: imgs.slice(0, 8)});
  });
  // user 气泡也看一下
  const bubbles = document.querySelectorAll('[data-user-message-bubble]').length;
  return {n: rows.length, rows: rows, bubbles: bubbles};
}"""

p = sync_playwright().start()
b = p.chromium.connect_over_cdp(ag.CDP)
for ctx in b.contexts:
    for x in ctx.pages:
        if "chatgpt.com" not in (x.url or "").lower():
            continue
        print("---- %s" % x.url)
        x.mouse.wheel(0, -8000)
        x.wait_for_timeout(2000)
        x.mouse.wheel(0, 12000)
        x.wait_for_timeout(2500)
        s = x.evaluate(JS)
        print("  消息节点 %d 个 | user 气泡 %d 个" % (s["n"], s["bubbles"]))
        for r in s["rows"]:
            print("  role=%-10s nImg=%d | %s" % (r["role"], r["nImg"], r["txt"][:50]))
            for im in r["imgs"]:
                print("        %-5s %4dx%-5d alt=%s" % (im["kind"], im["w"], im["h"], im["alt"]))
p.stop()
