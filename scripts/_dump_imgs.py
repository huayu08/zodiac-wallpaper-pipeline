# -*- coding: utf-8 -*-
"""把指定会话里的图按真实比例分类导出到指定目录（诊断/捞图用）。

用法：python _dump_imgs.py [URL关键字] [输出目录]
  python _dump_imgs.py 6aacb33c "F:/somewhere/dir"
"""
import os
import sys
import base64
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"
OUT = (sys.argv[2] if len(sys.argv) > 2
       else r"F:\WorkBuddyAssets\12星座壁纸\_清理暂存_2026-09-17\诊断_六宫格")
os.makedirs(OUT, exist_ok=True)

JS_LIST = r"""() => {
  const seen = new Set(); const all = [];
  [...document.querySelectorAll('img')].forEach(im => {
    const s = im.currentSrc || im.src || '';
    if (!s.includes('/backend-api/estuary/content')) return;
    if (!(im.complete && im.naturalWidth)) return;
    const m = s.match(/[?&]id=([A-Za-z0-9_]+)/);
    const k = m ? m[1] : s;
    if (seen.has(k)) return;
    seen.add(k);
    all.push({id: k, w: im.naturalWidth, h: im.naturalHeight});
  });
  return {all: all};
}"""

JS_EXPORT = r"""async (targetId) => {
  const cands = [...document.querySelectorAll('img')].filter(i =>
    ((i.currentSrc || i.src || '').includes(targetId)));
  for (const img of cands) {
    img.scrollIntoView({block: 'center'});
    for (let k = 0; k < 24 && !(img.complete && img.naturalWidth); k++) {
      await new Promise(r => setTimeout(r, 500));
    }
    if (img.complete && img.naturalWidth) {
      const c = document.createElement('canvas');
      c.width = img.naturalWidth; c.height = img.naturalHeight;
      c.getContext('2d').drawImage(img, 0, 0);
      return {data: c.toDataURL('image/png'), w: c.width, h: c.height};
    }
  }
  return {err: 'not-loaded'};
}"""

p = sync_playwright().start()
b = p.chromium.connect_over_cdp(CDP)
want = sys.argv[1] if len(sys.argv) > 1 else None
if want:
    for pg in b.contexts[0].pages:
        if want in pg.url:
            best = pg
            break
    best_n = len(best.evaluate(JS_LIST)["all"])
else:
    best, best_n = None, -1
    for pg in b.contexts[0].pages:
        if "chatgpt.com" not in pg.url.lower():
            continue
        try:
            n = len(pg.evaluate(JS_LIST)["all"])
        except Exception:
            n = -1
        if n > best_n:
            best, best_n = pg, n
print("用标签页 %s（%d 张图）" % (best.url, best_n))
best.bring_to_front()
best.wait_for_timeout(1000)
for x in best.evaluate(JS_LIST)["all"]:
    r = best.evaluate(JS_EXPORT, x["id"])
    if "err" in r:
        print("  %s FAIL %s" % (x["id"][-8:], r["err"]))
        continue
    r_ratio = r["w"] / r["h"]
    tag = "竖版壁纸" if 0.30 <= r_ratio <= 0.65 else ("横版/封面" if r_ratio > 1.5 else "其它")
    path = os.path.join(OUT, "%s_%dx%d_%s.png" % (x["id"][-8:], r["w"], r["h"], tag))
    with open(path, "wb") as f:
        f.write(base64.b64decode(r["data"].split(",", 1)[1]))
    print("  %s  ratio=%.2f  %s" % (os.path.basename(path), r_ratio, tag))
p.stop()
