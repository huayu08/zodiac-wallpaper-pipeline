# -*- coding: utf-8 -*-
"""dump 首页 composer 的真实 DOM 结构（新版可能不再用 div#prompt-textarea.ProseMirror）。"""
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"
JS = r"""() => {
  const out = {ce: [], pm: [], forms: [], submitBtns: []};
  document.querySelectorAll('[contenteditable]').forEach((e, i) => {
    out.ce.push({i: i, tag: e.tagName, id: e.id || '', cls: String(e.className || '').slice(0, 70),
                 ce: e.getAttribute('contenteditable'), ph: e.getAttribute('placeholder') || '',
                 aria: e.getAttribute('aria-label') || '', role: e.getAttribute('role') || '',
                 inForm: !!e.closest('form'), vis: !!(e.offsetWidth || e.offsetHeight)});
  });
  document.querySelectorAll('.ProseMirror').forEach(e => {
    out.pm.push({tag: e.tagName, id: e.id || '', cls: String(e.className || '').slice(0, 70),
                 inForm: !!e.closest('form'), vis: !!(e.offsetWidth || e.offsetHeight)});
  });
  document.querySelectorAll('form').forEach((f, i) => {
    out.forms.push({i: i, cls: String(f.className || '').slice(0, 60),
                    txt: (f.innerText || '').replace(/\s+/g, ' ').slice(0, 60),
                    ceCount: f.querySelectorAll('[contenteditable]').length});
  });
  [...document.querySelectorAll('button')].forEach(btn => {
    const cls = String(btn.className || '');
    if (cls.includes('composer-submit') || cls.includes('submit')) {
      out.submitBtns.push({cls: cls.slice(0, 80), aria: btn.getAttribute('aria-label') || '',
                           tid: btn.getAttribute('data-testid') || '',
                           vis: !!(btn.offsetWidth || btn.offsetHeight)});
    }
  });
  return out;
}"""

p = sync_playwright().start()
b = p.chromium.connect_over_cdp(CDP)
ctx = b.contexts[0]
pg = ctx.new_page()
pg.bring_to_front()
pg.goto("https://chatgpt.com/", wait_until="domcontentloaded", timeout=60000)
pg.wait_for_timeout(18000)
s = pg.evaluate(JS)
print("---- contenteditable (%d) ----" % len(s["ce"]))
for x in s["ce"]:
    print("  %s id=%s cls=%s ce=%s inForm=%s vis=%s aria=%s ph=%s"
          % (x["tag"], x["id"], x["cls"], x["ce"], x["inForm"], x["vis"], x["aria"][:24], x["ph"][:20]))
print("---- .ProseMirror (%d) ----" % len(s["pm"]))
for x in s["pm"]:
    print("  %s id=%s cls=%s inForm=%s vis=%s" % (x["tag"], x["id"], x["cls"], x["inForm"], x["vis"]))
print("---- form (%d) ----" % len(s["forms"]))
for x in s["forms"]:
    print("  [%d] cls=%s ceCount=%d txt=%s" % (x["i"], x["cls"], x["ceCount"], x["txt"]))
print("---- submit 按钮 (%d) ----" % len(s["submitBtns"]))
for x in s["submitBtns"]:
    print("  cls=%s aria=%s tid=%s vis=%s" % (x["cls"], x["aria"], x["tid"], x["vis"]))
pg.close()
p.stop()
