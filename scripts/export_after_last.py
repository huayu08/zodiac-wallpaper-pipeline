# -*- coding: utf-8 -*-
"""把指定 ChatGPT 会话里「最后一条 user 消息之后」的全部 estuary 图用 canvas 导出到本地。

为什么不用联网下载：坑⑳（DNS/代理挡 estuary，且页面 fetch 同源失败）。canvas 导出走页面内同源，稳定。
⚠️ 参考图附件也会被导出（1024x1536 r=0.67）——按文件名里的尺寸自行过滤。

用法：
  python export_after_last.py <会话URL子串> <输出目录>
"""
import os
import sys
import base64
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"
WANT, OUT = sys.argv[1], sys.argv[2]
os.makedirs(OUT, exist_ok=True)

JS = r"""
() => {
  const us = document.querySelectorAll('[data-message-author-role="user"]');
  const lastU = us.length ? us[us.length - 1] : null;
  const ids = {};
  document.querySelectorAll('img').forEach(im => {
    const s = im.currentSrc || im.src || '';
    if (!s.includes('estuary')) return;
    if (lastU && !(lastU.compareDocumentPosition(im) & Node.DOCUMENT_POSITION_FOLLOWING)) return;
    const m = s.match(/[?&]id=([A-Za-z0-9_]+)/);
    ids[m ? m[1] : s.slice(-20)] = 1;
  });
  const pick = {};
  document.querySelectorAll('img').forEach(im => {
    const s = im.currentSrc || im.src || '';
    if (!s.includes('estuary')) return;
    const m = s.match(/[?&]id=([A-Za-z0-9_]+)/);
    const id = m ? m[1] : s.slice(-20);
    if (!ids[id]) return;
    const good = im.complete && !!im.naturalWidth;
    if (!pick[id] || (good && !(pick[id].complete && pick[id].naturalWidth))) pick[id] = im;
  });
  const res = [];
  Object.keys(ids).forEach(id => {
    const im = pick[id];
    if (!im || !im.complete || !im.naturalWidth) { res.push({id: id, ok: false}); return; }
    const c = document.createElement('canvas');
    c.width = im.naturalWidth; c.height = im.naturalHeight;
    c.getContext('2d').drawImage(im, 0, 0);
    res.push({id: id, ok: true, w: im.naturalWidth, h: im.naturalHeight,
              data: c.toDataURL('image/png')});
  });
  return res;
}
"""

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp(CDP)
    pg = None
    for ctx in b.contexts:
        for t in ctx.pages:
            if "chatgpt.com" in t.url and WANT in t.url:
                pg = t
    if pg is None:
        print("TAB_NOT_FOUND")
        raise SystemExit(1)
    pg.mouse.wheel(0, 4000)          # 触发懒加载（坑⑳）
    pg.wait_for_timeout(2500)
    res = pg.evaluate(JS)
    print("after-last-user images:", len(res))
    for i, r in enumerate(res, 1):
        if not r.get("ok"):
            print("  %d) id=%s NOT_LOADED" % (i, r["id"][-14:]))
            continue
        raw = base64.b64decode(r["data"].split(",", 1)[1])
        fn = os.path.join(OUT, "p_%02d_%dx%d.png" % (i, r["w"], r["h"]))
        with open(fn, "wb") as f:
            f.write(raw)
        print("  %d) %dx%d r=%.2f -> %s" % (i, r["w"], r["h"], r["w"] / r["h"], fn))
