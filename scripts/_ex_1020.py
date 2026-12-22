# -*- coding: utf-8 -*-
"""2026-10-20 会话接管：导出当前会话里所有合格竖图（canvas 导出 + MD5 去重 + DOM 顺序）。
用法: python _ex_1020.py <会话key> <输出前缀> <输出目录> [起始序号]
"""
import sys, os, json, hashlib, base64, time
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"
KEY = sys.argv[1]
PREFIX = sys.argv[2]
OUTDIR = sys.argv[3]
START = int(sys.argv[4]) if len(sys.argv) > 4 else 1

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
    if (im.closest('[class*="user-message"]')) return;
    const w = im.naturalWidth, h = im.naturalHeight;
    if (!w || !h) return;
    const r = w / h;
    if (r < 0.30 || r > 0.65) return;
    const k = keyOf(im);
    if (seen[k]) return;
    seen[k] = 1;
    out.push({key: k, w: w, h: h, alt: (im.alt || '').slice(0, 30)});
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
  if (im.naturalWidth < 400) return null;
  const c = document.createElement('canvas');
  c.width = im.naturalWidth; c.height = im.naturalHeight;
  c.getContext('2d').drawImage(im, 0, 0);
  try { return c.toDataURL('image/png'); } catch (e) { return 'ERR:' + e.message; }
}"""

os.makedirs(OUTDIR, exist_ok=True)
with sync_playwright() as pw:
    b = pw.chromium.connect_over_cdp(CDP)
    pg = None
    for c in b.contexts:
        for x in c.pages:
            if KEY and KEY in x.url:
                pg = x
    if not pg:
        print("NO PAGE", KEY); raise SystemExit(1)
    # 滚动触发懒加载
    for _ in range(3):
        pg.mouse.wheel(0, 1200); time.sleep(0.8)
    time.sleep(1)
    items = pg.evaluate(JS_SCAN)
    print("候选竖图:", len(items))
    seen_md5 = set()
    n = 0
    for it in items:
        data = pg.evaluate(JS_DUMP, it["key"])
        if not data or data.startswith("ERR") or not data.startswith("data:"):
            print("  跳过(导出失败)", it["key"], it["w"], it["h"]); continue
        raw = base64.b64decode(data.split(",", 1)[1])
        md5 = hashlib.md5(raw).hexdigest()
        if md5 in seen_md5:
            print("  跳过(重复)", it["key"]); continue
        seen_md5.add(md5)
        n += 1
        fn = os.path.join(OUTDIR, "%s_%02d.png" % (PREFIX, START + n - 1))
        open(fn, "wb").write(raw)
        print("  导出 %s  %dx%d  md5=%s" % (os.path.basename(fn), it["w"], it["h"], md5[:10]))
    print("合计导出:", n)
