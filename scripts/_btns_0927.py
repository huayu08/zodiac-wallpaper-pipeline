# -*- coding: utf-8 -*-
"""dump form 内按钮与上传通道（确认新版发送按钮、#upload-photos 是否还在）。"""
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"
JS = r"""() => {
  const f = document.querySelector('form');
  const btns = f ? [...f.querySelectorAll('button')].map(b => ({
      cls: String(b.className || '').slice(0, 90),
      tid: b.getAttribute('data-testid') || '',
      aria: b.getAttribute('aria-label') || '',
      title: b.getAttribute('title') || '',
      dis: b.disabled || b.getAttribute('aria-disabled') === 'true',
      vis: !!(b.offsetWidth || b.offsetHeight)
  })) : [];
  const files = [...document.querySelectorAll('input[type=file]')].map(i => ({
      id: i.id || '', accept: (i.getAttribute('accept') || '').slice(0, 30),
      hidden: i.hidden, cls: String(i.className || '').slice(0, 40)}));
  const ph = document.querySelector('input#upload-photos');
  return {nBtns: btns.length, btns: btns, files: files, hasUploadPhotos: !!ph,
          anyButtonTexts: [...document.querySelectorAll('button')].map(b => (b.innerText || '').trim())
              .filter(Boolean).slice(0, 12)};
}"""

p = sync_playwright().start()
b = p.chromium.connect_over_cdp(CDP)
ctx = b.contexts[0]
pg = ctx.new_page()
pg.bring_to_front()
pg.goto("https://chatgpt.com/", wait_until="domcontentloaded", timeout=60000)
pg.wait_for_timeout(16000)
s = pg.evaluate(JS)
print("form 内按钮 %d 个:" % s["nBtns"])
for x in s["btns"]:
    print("  cls=%-90s tid=%-16s aria=%-16s dis=%s vis=%s"
          % (x["cls"], x["tid"], x["aria"], x["dis"], x["vis"]))
print("#upload-photos 存在:", s["hasUploadPhotos"])
print("file input:")
for x in s["files"]:
    print("  id=%-18s accept=%-30s hidden=%s" % (x["id"], x["accept"], x["hidden"]))
print("页面按钮文本:", s["anyButtonTexts"])
pg.close()
p.stop()
