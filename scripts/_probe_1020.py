# -*- coding: utf-8 -*-
"""2026-10-20 只读排障：dump 会话页里所有 img 的 src 类型/尺寸/祖先信息。"""
import sys, json
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"
KEY = sys.argv[1] if len(sys.argv) > 1 else ""

JS = r"""() => {
  const out = [];
  document.querySelectorAll('img').forEach(im => {
    const s = (im.currentSrc || im.src || '');
    if (!s) return;
    if (s.includes('/images/ecosystem/') || s.includes('avatar')) return;
    let chain = [], n = im, d = 0;
    while (n && d < 8) {
      const attrs = {};
      if (n.dataset) Object.keys(n.dataset).forEach(k => attrs[k] = String(n.dataset[k]).slice(0, 60));
      chain.push({tag: n.tagName, cls: (n.className && n.className.toString().slice(0, 70)) || '', attrs});
      n = n.parentElement; d++;
    }
    out.push({
      src: s.slice(0, 90),
      w: im.naturalWidth, h: im.naturalHeight,
      cw: im.clientWidth, ch: im.clientHeight,
      alt: (im.alt || '').slice(0, 40),
      complete: im.complete,
      chain: chain.slice(0, 6),
    });
  });
  const turns = document.querySelectorAll('[data-turn-key]').length;
  const imgsInLastTurn = (() => {
    const t = document.querySelectorAll('[data-turn-key]');
    if (!t.length) return -1;
    return t[t.length - 1].querySelectorAll('img').length;
  })();
  return {imgs: out, turns, imgsInLastTurn, bodyLen: (document.body.innerText || '').length};
}"""

with sync_playwright() as pw:
    b = pw.chromium.connect_over_cdp(CDP)
    target = None
    for c in b.contexts:
        for pg in c.pages:
            if KEY and KEY in pg.url:
                target = pg
    if not target:
        print("NO PAGE for key=%r" % KEY); raise SystemExit(1)
    r = target.evaluate(JS)
    print("URL:", target.url)
    print("turns:", r["turns"], "imgsInLastTurn:", r["imgsInLastTurn"], "bodyLen:", r["bodyLen"])
    for i, x in enumerate(r["imgs"], 1):
        print("[%02d] %sx%s client=%sx%s complete=%s alt=%r src=%s"
              % (i, x["w"], x["h"], x["cw"], x["ch"], x["complete"], x["alt"], x["src"]))
    if r["imgs"]:
        print("--- last img chain:")
        for c in r["imgs"][-1]["chain"]:
            print("   ", c["tag"], c["cls"], json.dumps(c["attrs"], ensure_ascii=False)[:200])
