# -*- coding: utf-8 -*-
"""只改草稿标题（真实点击 .js_title_main + Ctrl+V 粘贴 + 真实「保存为草稿」），不碰正文。

背景：rebuild 的 parse_title 只跳过 # 开头的行，标题 md 里的 `>` 引用行被当成标题写进了草稿。
重跑 rebuild 会重传 12 张图（素材库重复污染，不可逆），故只改标题。
安全前提（硬校验）：当前编辑器 qpic 图必须恰为 12，否则中止。
路径写死（坑⑲）。
"""
import os
import glob
import sys
from playwright.sync_api import sync_playwright
import pyperclip

BATCH = r"F:\WorkBuddyAssets\12星座壁纸\2026-09-23_暗夜红玫银棘"


def parse_title(batch_dir):
    files = glob.glob(os.path.join(batch_dir, "标题_*.md"))
    with open(files[0], encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            return s.strip("*").strip()
    return None


TITLE = parse_title(BATCH)
print("目标标题：%s（%d 字）" % (TITLE, len(TITLE)))
if not TITLE:
    sys.exit(1)

p = sync_playwright().start()
b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
pg = None
for ctx in b.contexts:
    for x in ctx.pages:
        if "appmsg_edit" in x.url and "action=edit&" in x.url:
            pg = x
            break
    if pg:
        break
if not pg:
    print("NO_EDITOR")
    sys.exit(2)
pg.bring_to_front()
pg.wait_for_timeout(800)
print("编辑页：%s" % pg.url[:110])

# 硬校验：正文必须恰 12 张 qpic 图（防止改错页面/正文已被重置）
st = pg.evaluate("""() => {
  const pms=document.querySelectorAll('div.ProseMirror'); const pm=pms[pms.length-1];
  const t=document.querySelector('#title');
  return {qpic: pm? pm.querySelectorAll('img[src*="qpic.cn"]').length : -1,
          txtLen: pm? (pm.innerText||'').trim().length : -1,
          title: t? t.value : null};
}""")
print("改前：qpic=%s txtLen=%s\n      title=%r" % (st["qpic"], st["txtLen"], st["title"]))
if st["qpic"] != 12 or st["txtLen"] < 300:
    print("ABORT：正文不是预期的 12 图 + 文案，拒绝改标题")
    sys.exit(3)

# 真实点击标题可编辑区（坑⑨a：直接点 #title 无效，要点 .js_title_main）
box = pg.locator(".js_title_main").first
box.click(timeout=15000)
pg.wait_for_timeout(400)
pg.keyboard.press("Control+A")
pg.wait_for_timeout(200)
pg.keyboard.press("Delete")
pg.wait_for_timeout(300)
pyperclip.copy(TITLE)
pg.keyboard.press("Control+V")
pg.wait_for_timeout(900)

got = pg.evaluate("() => { const t=document.querySelector('#title'); return t? t.value : null; }")
print("改后 title=%r" % got)
if not got or got.strip() != TITLE:
    print("❌ 标题写入未生效（未保存，请检查）")
    sys.exit(4)

# 真实点击「保存为草稿」
btn = None
for sel in ('button:has-text("保存为草稿")', 'a:has-text("保存为草稿")',
            '#js_submit button', 'button.js_submit'):
    try:
        c = pg.locator(sel).first
        c.wait_for(state="visible", timeout=6000)
        btn = c
        break
    except Exception:
        continue
if btn is None:
    print("⚠️ 未找到「保存为草稿」按钮：标题已改但未落库，请人工点一次保存")
    sys.exit(5)
btn.click(timeout=15000)
pg.wait_for_timeout(5000)
after = pg.evaluate("() => { const t=document.querySelector('#title'); return t? t.value : null; }")
print("已点保存；保存后 title=%r（编辑器可能被重置，属正常，坑⑪）" % after)
p.stop()
print("TITLE_FIXED")
