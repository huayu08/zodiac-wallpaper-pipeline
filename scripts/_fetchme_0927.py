# -*- coding: utf-8 -*-
"""决定性实验：在页面上下文里 fetch session / me / conversation-init，
区分「cookie 有效但前端拿不到身份」还是「后端判定匿名」。不打印任何 token 内容。"""
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"
JS = r"""async () => {
  const out = {};
  try {
    const s = await (await fetch('/api/auth/session', {credentials: 'include'})).json();
    out.hasUser = !!s.user;
    out.userIdPrefix = s.user ? String(s.user.id).slice(0, 6) : null;
    out.tokenLen = (s.accessToken || '').length;
    const hdr = s.accessToken ? {'Authorization': 'Bearer ' + s.accessToken,
                                'Content-Type': 'application/json'} : {'Content-Type': 'application/json'};
    const r1 = await fetch('/backend-api/me', {credentials: 'include', headers: hdr});
    const j1 = await r1.json();
    out.meStatus = r1.status;
    out.meIdPrefix = String(j1.id || '').slice(0, 8);
    out.meHasEmail = !!j1.email;
    const r2 = await fetch('/backend-api/conversation/init', {
        method: 'POST', credentials: 'include', headers: hdr,
        body: JSON.stringify({})});
    out.initStatus = r2.status;
    out.initBody = (await r2.text()).slice(0, 160);
  } catch (e) {
    out.err = String(e).slice(0, 200);
  }
  return out;
}"""

p = sync_playwright().start()
b = p.chromium.connect_over_cdp(CDP)
ctx = b.contexts[0]
pg = ctx.new_page()
pg.bring_to_front()
pg.goto("https://chatgpt.com/", wait_until="domcontentloaded", timeout=60000)
pg.wait_for_timeout(12000)
print(pg.evaluate(JS))
pg.close()
p.stop()
