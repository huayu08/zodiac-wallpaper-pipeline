# -*- coding: utf-8 -*-
"""打开 ChatGPT 登录页（供人登录）：依次尝试 chatgpt.com/auth/login 与 auth.openai.com/log-in。"""
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"

JS = r"""() => {
  const ta = document.querySelector('div#prompt-textarea.ProseMirror');
  const t = document.body.innerText.replace(/\s+/g, ' ');
  const inputs = [...document.querySelectorAll('input')]
      .filter(i => i.type !== 'file')
      .map(i => (i.type || '') + '/' + (i.name || i.id || '')).slice(0, 8);
  const btns = [...document.querySelectorAll('button,a')]
      .map(b => (b.innerText || '').trim()).filter(s => s && s.length < 22).slice(0, 14);
  return {url: location.href, title: document.title, composer: !!ta,
          inputs: inputs, btns: btns, body: t.slice(0, 260)};
}"""

p = sync_playwright().start()
b = p.chromium.connect_over_cdp(CDP)
ctx = b.contexts[0]

pg = None
for x in ctx.pages:
    if "chatgpt.com" in (x.url or "").lower() or "openai.com" in (x.url or "").lower():
        pg = x
        break
if pg is None:
    pg = ctx.new_page()
pg.bring_to_front()

for url in ["https://chatgpt.com/auth/login", "https://auth.openai.com/log-in"]:
    try:
        r = pg.goto(url, wait_until="domcontentloaded", timeout=60000)
        print("goto %s → HTTP %s" % (url, r.status if r else "?"))
    except Exception as e:
        print("goto %s → ERR %s" % (url, str(e).splitlines()[0][:120]))
        continue
    pg.wait_for_timeout(12000)
    try:
        s = pg.evaluate(JS)
    except Exception as e:
        print("  evaluate 失败:", str(e)[:100])
        continue
    print("  URL=%s | title=%s | composer=%s" % (s["url"], s["title"], s["composer"]))
    print("  输入框:", s["inputs"])
    print("  按钮:", s["btns"])
    print("  BODY:", s["body"])
    if s["inputs"] or "auth.openai.com" in s["url"]:
        print(">>> 已在登录页，请人来操作")
        break

pg.bring_to_front()
p.stop()
