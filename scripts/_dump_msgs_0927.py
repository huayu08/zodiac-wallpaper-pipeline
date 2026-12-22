# -*- coding: utf-8 -*-
"""dump 新版消息容器的 DOM 属性（data-message-author-role 是否还存在）。"""
import sys
sys.path.insert(0, r"C:\Users\Administrator\.workbuddy\skills\zodiac-wallpaper-pipeline\scripts")
import auto_gen as ag                          # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

JS = r"""() => {
  const out = {roleCount: document.querySelectorAll('[data-message-author-role]').length,
               turnCount: document.querySelectorAll('[data-testid^="conversation-turn"]').length,
               articles: document.querySelectorAll('article').length,
               turns: [], dataAttrs: []};
  document.querySelectorAll('[data-turn], [data-testid^="conversation-turn"]').forEach((e, i) => {
    if (i > 8) return;
    out.turns.push({tag: e.tagName, tid: e.getAttribute('data-testid') || '',
                    turn: e.getAttribute('data-turn') || '',
                    cls: String(e.className || '').slice(0, 60),
                    txt: (e.innerText || '').replace(/\s+/g, ' ').slice(0, 70)});
  });
  // 收集页面上所有 data-* 属性名（前 40 个），找线索
  const names = new Set();
  document.querySelectorAll('main *').forEach(e => {
    for (const a of e.attributes) if (a.name.startsWith('data-')) names.add(a.name);
  });
  out.dataAttrs = [...names].slice(0, 40);
  return out;
}"""

p = sync_playwright().start()
b = p.chromium.connect_over_cdp(ag.CDP)
for ctx in b.contexts:
    for x in ctx.pages:
        if "chatgpt.com" not in (x.url or "").lower():
            continue
        print("---- %s" % x.url)
        s = x.evaluate(JS)
        print("  [data-message-author-role] 数 = %d" % s["roleCount"])
        print("  [data-testid^=conversation-turn] 数 = %d" % s["turnCount"])
        print("  <article> 数 = %d" % s["articles"])
        print("  turn 元素:")
        for t in s["turns"]:
            print("     %-6s tid=%-24s turn=%-10s | %s" % (t["tag"], t["tid"], t["turn"], t["txt"]))
        print("  page data-* 属性名:", s["dataAttrs"])
p.stop()
