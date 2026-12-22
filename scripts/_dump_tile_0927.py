# -*- coding: utf-8 -*-
"""dump 附件缩略图与消息图片的真实 URL 形态（新版是否还用 estuary CDN）。"""
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"
JS = r"""() => {
  const form = document.querySelector('form');
  const tiles = form ? [...form.querySelectorAll('img')].map(i => ({
      src: (i.currentSrc || i.src || '').slice(0, 130),
      w: i.naturalWidth, h: i.naturalHeight})) : [];
  const all = [];
  const seen = new Set();
  [...document.querySelectorAll('img')].forEach(i => {
    const s = i.currentSrc || i.src || '';
    const key = s.split('?')[0];
    if (seen.has(key)) return;
    seen.add(key);
    all.push({src: s.slice(0, 130), w: i.naturalWidth, h: i.naturalHeight});
  });
  return {formTiles: tiles, allImgs: all.slice(0, 25), nAll: all.length};
}"""

p = sync_playwright().start()
b = p.chromium.connect_over_cdp(CDP)
ctx = b.contexts[0]
n = 0
for x in ctx.pages:
    if "chatgpt.com" not in (x.url or "").lower():
        continue
    n += 1
    try:
        s = x.evaluate(JS)
    except Exception as e:
        print("[%d] evaluate 失败 %s" % (n, str(e)[:80]))
        continue
    print("---- [%d] %s" % (n, x.url))
    print("  form 内附件缩略图 %d 张:" % len(s["formTiles"]))
    for t in s["formTiles"]:
        print("    %s  (%dx%d)" % (t["src"], t["w"], t["h"]))
    print("  页面全部唯一图片 %d 张（前 25）:" % s["nAll"])
    for t in s["allImgs"]:
        print("    %s  (%dx%d)" % (t["src"], t["w"], t["h"]))
if n == 0:
    print("NO_PAGE")
p.stop()
