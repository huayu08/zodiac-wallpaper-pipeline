# -*- coding: utf-8 -*-
"""定位混入的 946x2048 图节点在 DOM 里的位置（判断它是不是参考图附件）。"""
import sys
sys.path.insert(0, r"C:\Users\Administrator\.workbuddy\skills\zodiac-wallpaper-pipeline\scripts")
import auto_gen as ag                          # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

JS = r"""() => {
  const out = [];
  [...document.querySelectorAll('img')].forEach(im => {
    const s = im.currentSrc || im.src || '';
    if (!s.startsWith('blob:')) return;
    if (im.naturalWidth === 841) return;              // 只看异常尺寸那张
    const chain = [];
    let e = im;
    for (let i = 0; i < 10 && e; i++) {
      chain.push(e.tagName + (e.className ? '.' + String(e.className).split(' ').slice(0, 3).join('.') : '') +
                 (e.getAttribute && e.getAttribute('data-message-author-role')
                   ? '[' + e.getAttribute('data-message-author-role') + ']' : ''));
      e = e.parentElement;
    }
    out.push({w: im.naturalWidth, h: im.naturalHeight, chain: chain,
              hasAlt: im.getAttribute('alt') || '',
              inAssist: !!im.closest('[data-message-author-role="assistant"]'),
              inUser: !!im.closest('[data-message-author-role="user"]')});
  });
  return out;
}"""

p = sync_playwright().start()
b = p.chromium.connect_over_cdp(ag.CDP)
for ctx in b.contexts:
    for x in ctx.pages:
        if "chatgpt.com" not in (x.url or "").lower():
            continue
        for it in x.evaluate(JS):
            print("%dx%d inAssist=%s inUser=%s alt=%s" % (it["w"], it["h"], it["inAssist"], it["inUser"], it["hasAlt"]))
            print("   祖先链:", " < ".join(it["chain"]))
p.stop()
