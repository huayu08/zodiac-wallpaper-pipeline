# -*- coding: utf-8 -*-
"""按会话 key 导出合格竖图（r 0.42~0.48），canvas 导出原分辨率，文件名带 blob 短键。"""
import sys, os, base64, hashlib
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"
KEY = sys.argv[1]
OUT = sys.argv[2]
os.makedirs(OUT, exist_ok=True)

JS_LIST = r"""
() => {
  const seen = {}; const out = [];
  document.querySelectorAll('img').forEach(im => {
    const s = im.currentSrc || im.src || '';
    const m = s.match(/blob:https:\/\/chatgpt\.com\/([a-z0-9\-]+)/i);
    if (!m) return;
    const k = m[1];
    const w = im.naturalWidth||0, h = im.naturalHeight||0;
    if (!w||!h) return;
    const r = w/h;
    if (r < 0.42 || r > 0.48) return;
    if (seen[k]) return;
    seen[k] = 1;
    im.setAttribute('data-exkey', k);
    out.push({k: k, w: w, h: h});
  });
  return out;
}
"""

JS_EXPORT = r"""
(k) => {
  const im = document.querySelector('img[data-exkey="' + k + '"]');
  if (!im) return null;
  const c = document.createElement('canvas');
  c.width = im.naturalWidth; c.height = im.naturalHeight;
  c.getContext('2d').drawImage(im, 0, 0);
  try { return c.toDataURL('image/png'); } catch(e) { return 'ERR:' + e.message; }
}
"""

with sync_playwright() as pw:
    b = pw.chromium.connect_over_cdp(CDP)
    pg = None
    for ctx in b.contexts:
        for p in ctx.pages:
            if KEY in p.url:
                pg = p; break
    if pg is None:
        print("NOT FOUND", KEY); sys.exit(1)
    pg.bring_to_front()
    pg.mouse.wheel(0, 20000)
    pg.wait_for_timeout(1500)
    items = pg.evaluate(JS_LIST)
    print("found", len(items))
    for it in items:
        d = pg.evaluate(JS_EXPORT, it["k"])
        if not d or d.startswith("ERR"):
            print("fail", it["k"], d); continue
        raw = base64.b64decode(d.split(",", 1)[1])
        md5 = hashlib.md5(raw).hexdigest()[:8]
        fp = os.path.join(OUT, "s_%s_%s.png" % (it["k"][:8], md5))
        open(fp, "wb").write(raw)
        print("saved", fp, it["w"], "x", it["h"])
