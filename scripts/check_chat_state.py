# -*- coding: utf-8 -*-
"""ChatGPT 会话只读体检（不截图，规避坑㉖渲染卡死）。

输出：会话 URL / 消息时序（角色·文本摘要·图数）/ 全部 estuary 唯一图及真实尺寸 / 异常文本。
用途：任何阶段怀疑"卡住了/串批了/图不对"，先跑这个，30 秒看清事实。

  python check_chat_state.py            # 体检第一个 chatgpt 标签页
  python check_chat_state.py 6aacb33c   # 体检 URL 含该关键字的标签页
"""
import json
import sys
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"
WANT = sys.argv[1] if len(sys.argv) > 1 else None

JS = r"""() => {
  const msgs = [];
  document.querySelectorAll('[data-message-author-role]').forEach(n => {
    const role = n.getAttribute('data-message-author-role');
    const imgs = [];
    n.querySelectorAll('img').forEach(im => {
      const s = im.src || '';
      if (!s.includes('/backend-api/estuary/content')) return;
      const m = s.match(/[?&]id=([A-Za-z0-9_]+)/);
      const k = m ? m[1] : s;
      if (!imgs.includes(k)) imgs.push(k);
    });
    msgs.push({role: role, len: (n.innerText || '').length,
               head: (n.innerText || '').replace(/\s+/g, ' ').slice(0, 180), imgs: imgs});
  });
  const seen = {};
  document.querySelectorAll('img').forEach(im => {
    const s = im.src || '';
    if (!s.includes('/backend-api/estuary/content')) return;
    const m = s.match(/[?&]id=([A-Za-z0-9_]+)/);
    const k = m ? m[1] : s;
    if (!seen[k]) seen[k] = {w: im.naturalWidth, h: im.naturalHeight, done: im.complete};
  });
  const us = [...document.querySelectorAll('[data-message-author-role="user"]')];
  const last = us.length ? us[us.length - 1] : null;
  const after = [];
  if (last) document.querySelectorAll('img').forEach(im => {
    const s = im.src || '';
    if (!s.includes('/backend-api/estuary/content')) return;
    if (!(last.compareDocumentPosition(im) & Node.DOCUMENT_POSITION_FOLLOWING)) return;
    const m = s.match(/[?&]id=([A-Za-z0-9_]+)/);
    const k = m ? m[1] : s;
    if (!after.includes(k)) after.push(k);
  });
  return {url: location.href, title: document.title, msgs: msgs, imgs: seen, afterUser: after,
          stop: !!document.querySelector('[data-testid="stop-button"]'),
          body: document.body.innerText};
}"""

ABNORMAL = ["出了点问题", "Planned image set", "无法生成", "Something went wrong"]

p = sync_playwright().start()
b = p.chromium.connect_over_cdp(CDP)
pg = None
for ctx in b.contexts:
    for x in ctx.pages:
        if "chatgpt.com" not in x.url.lower():
            continue
        if WANT and WANT not in x.url:
            continue
        pg = x
        break
    if pg:
        break
if not pg:
    print("NO_CHAT_PAGE：找不到匹配的 chatgpt 标签页" + ("（关键字 %s）" % WANT if WANT else ""))
    raise SystemExit(1)
pg.bring_to_front()
pg.wait_for_timeout(700)
st = pg.evaluate(JS)

print("URL   : %s" % st["url"])
print("TITLE : %s" % st["title"])
print("STOP  : %s（True=正在生成）" % st["stop"])
for w in ABNORMAL:
    if w in st["body"]:
        print("⚠️ 异常文本命中：%s" % w)
print("\n--- 消息时序（%d 条）---" % len(st["msgs"]))
for i, m in enumerate(st["msgs"]):
    print("[%02d] %-9s len=%-5s imgs=%d  %s" % (i, m["role"], m["len"], len(m["imgs"]), m["head"][:110]))
    if m["imgs"]:
        print("        ids: %s" % ", ".join(x[:22] for x in m["imgs"]))

print("\n--- estuary 唯一图（%d 张）---" % len(st["imgs"]))
for k, v in st["imgs"].items():
    r = (v["w"] / v["h"]) if v["h"] else 0
    kind = "封面" if r > 1.5 else ("竖版壁纸" if 0.30 <= r <= 0.65 else "其它/参考图")
    print("  %-28s %sx%-5s ratio=%.2f %s" % (k[:28], v["w"], v["h"], r, kind))
print("\n最后一条 user 消息之后：%d 张" % len(st["afterUser"]))
p.stop()
