# -*- coding: utf-8 -*-
"""2026-10-20 封面导出：找会话里 ratio>1.5 的横图，canvas 导出为 封面/wechat_cover.png。
用法: python _cov_1020.py <会话key> <输出目录>
"""
import sys, os, base64, time
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"
KEY = sys.argv[1]
OUT = sys.argv[2]

JS_SCAN = r"""() => {
  const isImg = im => {
    const s = im.currentSrc || im.src || '';
    if (!s) return false;
    if (s.includes('/images/ecosystem/')) return false;
    return s.startsWith('blob:') || s.includes('/backend-api/estuary/content') || s.startsWith('data:image/');
  };
  const keyOf = im => {
    const s = im.currentSrc || im.src || '';
    const mb = s.match(/blob:https?:\/\/[^/]+\/([0-9a-fA-F-]{16,})/);
    if (mb) return 'blob:' + mb[1];
    const me = s.match(/[?&]id=([A-Za-z0-9_]+)/);
    if (me) return 'est:' + me[1];
    return 'data:' + s.length;
  };
  const out = [], seen = {};
  document.querySelectorAll('img').forEach(im => {
    if (!isImg(im)) return;
    if ((im.alt || '') === '用户附件') return;
    const w = im.naturalWidth, h = im.naturalHeight;
    if (!w || !h) return;
    if (w / h <= 1.5) return;
    if (w < 900) return;
    const k = keyOf(im);
    if (seen[k]) return;
    seen[k] = 1;
    out.push({key: k, w: w, h: h});
  });
  return out;
}"""

JS_DUMP = r"""(key) => {
  const keyOf = im => {
    const s = im.currentSrc || im.src || '';
    const mb = s.match(/blob:https?:\/\/[^/]+\/([0-9a-fA-F-]{16,})/);
    if (mb) return 'blob:' + mb[1];
    const me = s.match(/[?&]id=([A-Za-z0-9_]+)/);
    if (me) return 'est:' + me[1];
    return 'data:' + s.length;
  };
  const cands = [...document.querySelectorAll('img')].filter(i => {
    const s = i.currentSrc || i.src || '';
    return s && !s.includes('/images/ecosystem/') && keyOf(i) === key;
  });
  const im = cands.find(i => i.complete && i.naturalWidth) || cands[0];
  if (!im) return null;
  const c = document.createElement('canvas');
  c.width = im.naturalWidth; c.height = im.naturalHeight;
  c.getContext('2d').drawImage(im, 0, 0);
  try { return c.toDataURL('image/png'); } catch (e) { return 'ERR:' + e.message; }
}"""

os.makedirs(OUT, exist_ok=True)
with sync_playwright() as pw:
    b = pw.chromium.connect_over_cdp(CDP)
    pg = None
    for c in b.contexts:
        for x in c.pages:
            if KEY in x.url:
                pg = x
    if not pg:
        print("NO PAGE"); raise SystemExit(1)
    for _ in range(3):
        pg.mouse.wheel(0, 1400); time.sleep(0.8)
    time.sleep(1.5)
    items = pg.evaluate(JS_SCAN)
    print("横图候选:", [(i["w"], i["h"]) for i in items], flush=True)
    if not items:
        print("NO_COVER_YET"); raise SystemExit(2)
    it = items[-1]
    data = pg.evaluate(JS_DUMP, it["key"])
    if not data or not data.startswith("data:"):
        print("DUMP_FAIL", str(data)[:80]); raise SystemExit(3)
    raw = base64.b64decode(data.split(",", 1)[1])
    fn = os.path.join(OUT, "wechat_cover.png")
    open(fn, "wb").write(raw)
    print("OK", fn, it["w"], "x", it["h"])
