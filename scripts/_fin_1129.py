# -*- coding: utf-8 -*-
"""补标题 + 作者 + 保存草稿（2026-11-29）。
只用真实鼠标点击/键盘/粘贴；绝不触碰「发表/群发」。
"""
import sys, os, time
import pyperclip
from playwright.sync_api import sync_playwright

BATCH = r"F:\WorkBuddyAssets\12星座壁纸\2026-11-29_幽蓝夜裔"
TITLE = "深蓝银发的十二星座，你的本命星饰藏在第几张？（可直接保存）"
AUTHOR = "关注👉"

JS_FIND = r"""
() => {
  const out = {};
  const pms = [...document.querySelectorAll('div.ProseMirror')];
  const t = pms.find(n => (n.getAttribute('data-placeholder')||'').includes('标题'));
  if (t) { const r = t.getBoundingClientRect();
    out.title = [Math.round(r.x+r.width/2), Math.round(r.y+r.height/2), Math.round(r.width), Math.round(r.height), (t.innerText||'').trim()]; }
  const au = document.querySelector('#author, input[placeholder*="作者"], textarea[placeholder*="作者"]');
  if (au) { const r = au.getBoundingClientRect();
    out.author = [Math.round(r.x+r.width/2), Math.round(r.y+r.height/2), Math.round(r.width), Math.round(r.height), au.value||'']; }
  out.btns = [...document.querySelectorAll('button, a')].filter(n => {
    const t2 = (n.innerText||'').trim(); const r = n.getBoundingClientRect();
    return r.width>10 && r.height>10 && /保存|发表|群发/.test(t2) && t2.length < 14;
  }).map(n => { const r = n.getBoundingClientRect();
    return {t: (n.innerText||'').trim(), x: Math.round(r.x+r.width/2), y: Math.round(r.y+r.height/2)}; });
  return out;
}"""

def find_page(pw):
    b = pw.chromium.connect_over_cdp("http://127.0.0.1:9222")
    for c in b.contexts:
        for p in c.pages:
            if "appmsg_edit" in p.url:
                try:
                    n = p.evaluate("() => document.querySelectorAll('img[src*=\"qpic.cn\"]').length")
                except Exception:
                    n = 0
                if n:
                    return p, b, n
    return None, b, 0

pw = sync_playwright().start()
pg, b, n = find_page(pw)
if not pg:
    print("NO_EDIT_PAGE_WITH_IMAGES"); sys.exit(1)
pg.bring_to_front(); pg.set_default_timeout(20000)
print("编辑页 qpic=%d" % n)

# 滚到顶（真实滚轮）
for _ in range(6):
    pg.mouse.wheel(0, -3000); pg.wait_for_timeout(300)
pg.wait_for_timeout(800)

st = pg.evaluate(JS_FIND)
print("状态:", st)

# 用 JS 把标题/作者区滚进视口（只读式滚动，不改内容）
pg.evaluate("""() => {
  const pms=[...document.querySelectorAll('div.ProseMirror')];
  const t=pms.find(n=>(n.getAttribute('data-placeholder')||'').includes('标题'));
  if(t) t.scrollIntoView({block:'center'});
}""")
pg.wait_for_timeout(800)

st = pg.evaluate(JS_FIND)
if not st.get("title"):
    print("FAIL 找不到标题输入区"); sys.exit(2)

tx, ty = st["title"][0], st["title"][1]
print("点标题 (%d,%d) 当前=%r" % (tx, ty, st["title"][4]))
pg.mouse.click(tx, ty); pg.wait_for_timeout(500)
pg.keyboard.press("Control+A"); pg.wait_for_timeout(200)
pg.keyboard.press("Delete"); pg.wait_for_timeout(200)
pyperclip.copy(TITLE)
pg.keyboard.press("Control+V"); pg.wait_for_timeout(800)
cur = pg.evaluate(JS_FIND).get("title", [None]*5)[4]
print("标题写入后=%r" % cur)

# 作者
pg.evaluate("""() => {
  const au=document.querySelector('#author, input[placeholder*="作者"]');
  if(au) au.scrollIntoView({block:'center'});
}""")
pg.wait_for_timeout(600)
st = pg.evaluate(JS_FIND)
if st.get("author"):
    ax, ay = st["author"][0], st["author"][1]
    print("点作者框 (%d,%d) 当前=%r" % (ax, ay, st["author"][4]))
    pg.mouse.click(ax, ay); pg.wait_for_timeout(1200)
    # 下拉历史项
    opts = pg.evaluate("""() => [...document.querySelectorAll('li,[class*="dropdown"] *,[class*="suggestion"] *')]
        .filter(e => e.children.length===0 && (e.innerText||'').trim()==='关注👉' && e.offsetParent!==null)
        .map(e => { const r=e.getBoundingClientRect(); return [Math.round(r.x+r.width/2), Math.round(r.y+r.height/2)]; })""")
    print("下拉候选:", opts)
    if opts:
        pg.mouse.click(opts[0][0], opts[0][1]); pg.wait_for_timeout(600)
    else:
        pyperclip.copy(AUTHOR); pg.keyboard.press("Control+V"); pg.wait_for_timeout(500)
    print("作者写入后=%r" % pg.evaluate(JS_FIND).get("author", [None]*5)[4])
else:
    print("WARN 找不到作者框")

# 保存
st = pg.evaluate(JS_FIND)
save = [x for x in st.get("btns", []) if "保存" in x["t"]]
print("按钮候选:", st.get("btns"))
if not save:
    print("FAIL 找不到保存按钮"); sys.exit(3)
s = save[0]
if "发表" in s["t"] or "群发" in s["t"]:
    print("ABORT 目标是发表按钮"); sys.exit(4)
print("点「%s」(%d,%d)" % (s["t"], s["x"], s["y"]))
pg.mouse.click(s["x"], s["y"])
pg.wait_for_timeout(3000)

after = pg.evaluate("""() => ({url: location.href,
  qpic: document.querySelectorAll('img[src*="qpic.cn"]').length,
  toast: [...document.querySelectorAll('[class*="toast"],[class*="tip"]')].map(n=>n.innerText).join('|').slice(0,120)})""")
print("保存后:", after)
print("RESULT", "SAVED_OK" if "appmsgid" in after["url"] else "CHECK_MANUALLY")
