# -*- coding: utf-8 -*-
"""实测新版 ChatGPT composer 交互契约：输入文字后发送按钮的 aria-label 变化（全程真实键盘，不发送）。"""
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"

JS_BTNS = r"""() => {
  const f = document.querySelector('form');
  if (!f) return [];
  return [...f.querySelectorAll('button')].map(b => ({
    aria: b.getAttribute('aria-label') || '', tid: b.getAttribute('data-testid') || '',
    dis: b.disabled || b.getAttribute('aria-disabled') === 'true',
    vis: !!(b.offsetWidth || b.offsetHeight),
    cls: String(b.className || '').slice(0, 50)}));
}"""

p = sync_playwright().start()
b = p.chromium.connect_over_cdp(CDP)
ctx = b.contexts[0]
pg = ctx.new_page()
pg.bring_to_front()
pg.goto("https://chatgpt.com/", wait_until="domcontentloaded", timeout=60000)
pg.wait_for_timeout(15000)

composer = pg.locator('form .ProseMirror[contenteditable="true"]').first
print("composer 可见:", composer.is_visible(), "｜数量:",
      pg.locator('form .ProseMirror[contenteditable="true"]').count())

print("---- 输入前的按钮 ----")
for x in pg.evaluate(JS_BTNS):
    print("  aria=%-16s tid=%-14s dis=%s vis=%s" % (x["aria"], x["tid"], x["dis"], x["vis"]))

composer.click(timeout=15000)
pg.wait_for_timeout(800)
pg.keyboard.type("test", delay=120)
pg.wait_for_timeout(2500)

print("---- 输入 'test' 后的按钮 ----")
for x in pg.evaluate(JS_BTNS):
    print("  aria=%-16s tid=%-14s dis=%s vis=%s" % (x["aria"], x["tid"], x["dis"], x["vis"]))
print("composer 文本:", repr(pg.evaluate(
    r"""() => { const e = document.querySelector('form .ProseMirror[contenteditable="true"]');
                 return e ? e.innerText : null; }""")))

# 清空，不发送
pg.keyboard.press("Control+A")
pg.keyboard.press("Delete")
pg.wait_for_timeout(1200)
print("清空后按钮:")
for x in pg.evaluate(JS_BTNS):
    print("  aria=%-16s tid=%-14s dis=%s vis=%s" % (x["aria"], x["tid"], x["dis"], x["vis"]))
p.stop()
