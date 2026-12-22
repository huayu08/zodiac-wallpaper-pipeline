# -*- coding: utf-8 -*-
"""只读诊断：ChatGPT 页面 composer 就绪情况（排查「新开会话校验失败 hasComposer=False」）。

  python _diag_0927.py            # 所有 chatgpt 标签页
  python _diag_0927.py <关键字>   # 只看 URL 含关键字的页
"""
import sys
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"
WANT = sys.argv[1] if len(sys.argv) > 1 else None

JS = r"""() => {
  const ta = document.querySelector('div#prompt-textarea.ProseMirror');
  const pm = document.querySelectorAll('div.ProseMirror');
  const anyTa = document.querySelector('#prompt-textarea');
  const sbs = [...document.querySelectorAll('button')].filter(b =>
    String(b.className || '').includes('composer-submit-button-color'));
  return {
    url: location.href,
    title: document.title,
    ready: document.readyState,
    hasTa: !!ta,
    hasAnyTa: !!anyTa,
    anyTaTag: anyTa ? anyTa.tagName + '.' + String(anyTa.className || '').slice(0, 60) : '',
    nPM: pm.length,
    pmInfo: [...pm].slice(0, 4).map(p => p.tagName + '.' + String(p.className || '').slice(0, 50) + ' id=' + (p.id || '')),
    nSubmit: sbs.length,
    sbAl: sbs[0] ? (sbs[0].getAttribute('aria-label') || '') : 'NO_BTN',
    nMsg: document.querySelectorAll('[data-message-author-role]').length,
    body: document.body.innerText.replace(/\s+/g, ' ').slice(0, 500)
  };
}"""

p = sync_playwright().start()
b = p.chromium.connect_over_cdp(CDP)
n = 0
for ctx in b.contexts:
    for x in ctx.pages:
        u = (x.url or "").lower()
        if "chatgpt.com" not in u:
            continue
        if WANT and WANT not in x.url:
            continue
        n += 1
        try:
            st = x.evaluate(JS)
        except Exception as e:
            print("---- [%d] evaluate 失败: %s" % (n, str(e)[:120]))
            continue
        print("---- [%d] URL: %s" % (n, st["url"]))
        print("     TITLE: %s | ready=%s" % (st["title"], st["ready"]))
        print("     #prompt-textarea.ProseMirror = %s | #prompt-textarea = %s (%s)"
              % (st["hasTa"], st["hasAnyTa"], st["anyTaTag"]))
        print("     div.ProseMirror 数 = %d" % st["nPM"])
        for i in st["pmInfo"]:
            print("        - %s" % i)
        print("     submit 按钮数 = %d aria-label=%s" % (st["nSubmit"], st["sbAl"]))
        print("     nMsg = %d" % st["nMsg"])
        print("     BODY: %s" % st["body"])
if n == 0:
    print("NO_PAGE")
p.stop()
