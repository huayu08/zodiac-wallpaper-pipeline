# -*- coding: utf-8 -*-
"""对每张 blob 图打印完整祖先链（含 data-* 属性），找出可区分「第几批」的容器标识。"""
import sys
sys.path.insert(0, r"C:\Users\Administrator\.workbuddy\skills\zodiac-wallpaper-pipeline\scripts")
import auto_gen as ag                          # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

JS = r"""() => {
  const out = [];
  [...document.querySelectorAll('img')].forEach(im => {
    const s = im.currentSrc || im.src || '';
    if (!s.startsWith('blob:')) return;
    const chain = [];
    let e = im;
    for (let i = 0; i < 14 && e; i++) {
      const ds = [...e.attributes].filter(a => a.name.startsWith('data-'))
                  .map(a => a.name + '=' + String(a.value).slice(0, 22));
      chain.push(e.tagName + (ds.length ? '[' + ds.join(',') + ']' : ''));
      e = e.parentElement;
    }
    out.push({w: im.naturalWidth, h: im.naturalHeight, alt: im.getAttribute('alt') || '',
              chain: chain});
  });
  return out;
}"""

p = sync_playwright().start()
b = p.chromium.connect_over_cdp(ag.CDP)
for ctx in b.contexts:
    for x in ctx.pages:
        if "chatgpt.com" not in (x.url or "").lower():
            continue
        print("---- %s" % x.url)
        x.mouse.wheel(0, 15000)
        x.wait_for_timeout(3000)
        rs = x.evaluate(JS)
        print("  共 %d 张 blob 图" % len(rs))
        for i, r in enumerate(rs, 1):
            print("  [%d] %dx%d alt=%s" % (i, r["w"], r["h"], r["alt"]))
            for c in r["chain"]:
                if "data-" in c:
                    print("       ", c)
p.stop()
