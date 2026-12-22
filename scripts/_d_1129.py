# -*- coding: utf-8 -*-
"""只读：dump 所有 chatgpt 页的图片（blob 去重 + 真实尺寸 + alt），适配 2026-09-27 后新版 DOM。"""
import sys
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"
WANT = sys.argv[1] if len(sys.argv) > 1 else ""

JS = r"""
() => {
  const pages = {url: location.href, title: document.title, imgs: [], turns: 0};
  pages.turns = document.querySelectorAll('[data-turn-key]').length;
  const seen = {};
  document.querySelectorAll('img').forEach(im => {
    const s = im.currentSrc || im.src || '';
    let k = '';
    const m = s.match(/blob:https:\/\/chatgpt\.com\/([a-z0-9\-]+)/i);
    if (m) k = 'blob:' + m[1];
    else if (s.startsWith('data:')) k = 'data:' + s.length + ':' + s.slice(30, 60);
    else if (s.includes('estuary')) { const q = s.match(/[?&]id=([A-Za-z0-9_]+)/); k = 'est:' + (q ? q[1] : s.slice(-24)); }
    else k = s.slice(0, 60);
    if (!k) return;
    const w = im.naturalWidth || 0, h = im.naturalHeight || 0;
    if (!w || !h) return;
    if (seen[k]) return;
    seen[k] = 1;
    pages.imgs.push({k: k.slice(0, 40), w: w, h: h, r: +(w / h).toFixed(3),
                     alt: (im.alt || '').slice(0, 24),
                     inTurn: !!im.closest('[data-turn-key]')});
  });
  return pages;
}
"""

with sync_playwright() as pw:
    b = pw.chromium.connect_over_cdp(CDP)
    for ctx in b.contexts:
        for pg in ctx.pages:
            u = pg.url
            if "chatgpt.com" not in u:
                continue
            if WANT and WANT not in u:
                continue
            try:
                d = pg.evaluate(JS)
            except Exception as e:
                print("ERR", u[:60], e); continue
            print("=" * 70)
            print("PAGE:", d["url"])
            print("TITLE:", d["title"], "| turns:", d["turns"], "| imgs:", len(d["imgs"]))
            for im in d["imgs"]:
                print("   %-42s %4dx%-4d r=%.2f alt=%-18s turn=%s" %
                      (im["k"], im["w"], im["h"], im["r"], im["alt"], im["inTurn"]))
