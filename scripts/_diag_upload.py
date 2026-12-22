# -*- coding: utf-8 -*-
"""挂图通道只读诊断（不截图）。排查「参考图上传 120s 未确认完成」。

  python _diag_upload.py            # 诊断第一个 https://chatgpt.com/ 空白会话标签页
  python _diag_upload.py 6ab1efc6   # 诊断 URL 含关键字的标签页
"""
import sys
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"
WANT = sys.argv[1] if len(sys.argv) > 1 else None

JS = r"""() => {
  const inputs = [...document.querySelectorAll('input[type=file]')].map(el => {
    const r = el.getBoundingClientRect();
    return {id: el.id || '', accept: el.getAttribute('accept') || '',
            hidden: el.hidden, dis: el.disabled,
            w: Math.round(r.width), h: Math.round(r.height)};
  });
  const ph = document.querySelector('input#upload-photos');
  const tiles = [...document.querySelectorAll('form img, #thread-bottom img')]
      .filter(im => !/\/images\/ecosystem\//.test(im.currentSrc || im.src || ''));
  const dialogs = [...document.querySelectorAll('[role=dialog], .modal, [data-testid*=modal]')]
      .map(d => ({txt: (d.innerText || '').replace(/\s+/g, ' ').slice(0, 160),
                  vis: !!(d.offsetWidth || d.offsetHeight)}))
      .filter(d => d.vis);
  const sb = [...document.querySelectorAll('button')].filter(b =>
      String(b.className || '').includes('composer-submit-button-color'))[0];
  const t = document.body.innerText;
  return {
    url: location.href, title: document.title,
    phCount: ph ? 1 : 0,
    phAccept: ph ? (ph.getAttribute('accept') || '') : '',
    inputs: inputs,
    sbAl: sb ? (sb.getAttribute('aria-label') || '') : 'NO_SUBMIT_BTN',
    tiles: tiles.length,
    tileSrc: tiles.slice(0, 4).map(im => (im.currentSrc || im.src || '').slice(0, 90)),
    dialogs: dialogs,
    hasDup: /你已上传过此文件|already uploaded/i.test(t),
    composerText: (document.querySelector('form') ? document.querySelector('form').innerText : '')
        .replace(/\s+/g, ' ').slice(0, 200)
  };
}"""

p = sync_playwright().start()
b = p.chromium.connect_over_cdp(CDP)
pg = None
for ctx in b.contexts:
    for x in ctx.pages:
        u = x.url.lower()
        if "chatgpt.com" not in u:
            continue
        if WANT:
            if WANT not in x.url:
                continue
        else:
            # 默认挑空白会话页（url 末尾就是 chatgpt.com/ 或 /?）
            if x.url.rstrip("/").endswith("chatgpt.com"):
                pg = x
                break
            continue
        pg = x
        break
    if pg:
        break
if not pg:
    print("NO_PAGE：找不到匹配标签页")
    raise SystemExit(1)

st = pg.evaluate(JS)
print("URL    : %s" % st["url"])
print("TITLE  : %s" % st["title"])
print("SUBMIT : aria-label=%s" % st["sbAl"])
print("#upload-photos : count=%d accept=%s" % (st["phCount"], st["phAccept"]))
print("附件 tile 数   : %d" % st["tiles"])
for s in st["tileSrc"]:
    print("    - %s" % s)
print("重复文件弹层   : %s" % st["hasDup"])
print("可见弹层       : %d" % len(st["dialogs"]))
for d in st["dialogs"]:
    print("    - %s" % d["txt"])
print("composer 文本  : %s" % st["composerText"])
print("全部 file input:")
for i, x in enumerate(st["inputs"]):
    print("  [%d] id=%-18s accept=%-12s hidden=%s dis=%s rect=%sx%s"
          % (i, x["id"], x["accept"], x["hidden"], x["dis"], x["w"], x["h"]))
p.stop()
