# -*- coding: utf-8 -*-
"""清 cookie 后重开 ChatGPT：观察是否落到登录页（auth.openai.com 可达性）。"""
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"

JS = r"""() => {
  const ta = document.querySelector('div#prompt-textarea.ProseMirror');
  const t = document.body.innerText.replace(/\s+/g, ' ');
  const inputs = [...document.querySelectorAll('input')].map(i => i.type).slice(0, 6);
  return {url: location.href, composer: !!ta,
          login: /登录|Log in|Sign up|注册|Continue with|使用.*登录/i.test(t),
          inputs: inputs, body: t.slice(0, 260)};
}"""

p = sync_playwright().start()
b = p.chromium.connect_over_cdp(CDP)
ctx = b.contexts[0]

# 关掉 chrome-error 页
for x in list(ctx.pages):
    if (x.url or "").startswith("chrome-error://"):
        try:
            x.close()
            print("已关错误页")
        except Exception:
            pass

# 找或建 chatgpt 页
pg = None
for x in ctx.pages:
    if "chatgpt.com" in (x.url or "").lower():
        pg = x
        break
if pg is None:
    pg = ctx.new_page()
pg.bring_to_front()

for attempt in range(1, 4):
    try:
        r = pg.goto("https://chatgpt.com/", wait_until="domcontentloaded", timeout=60000)
        print("goto 第 %d 次 → HTTP %s" % (attempt, r.status if r else "?"))
    except Exception as e:
        print("goto 第 %d 次失败：%s" % (attempt, str(e).splitlines()[0][:140]))
        pg.wait_for_timeout(5000)
        continue
    pg.wait_for_timeout(10000)
    try:
        s = pg.evaluate(JS)
    except Exception as e:
        print("  evaluate 失败（导航中）：%s" % str(e)[:100])
        pg.wait_for_timeout(8000)
        continue
    print("  URL=%s composer=%s 登录UI=%s inputs=%s" % (s["url"], s["composer"], s["login"], s["inputs"]))
    print("  BODY: %s" % s["body"])
    if s["composer"] or s["login"]:
        break
    pg.wait_for_timeout(8000)
p.stop()
