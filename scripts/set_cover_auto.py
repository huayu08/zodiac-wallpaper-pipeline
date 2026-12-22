# ⛔ 已作废（2026-11-02）——请改用 set_cover.py / finalize_draft.py
#
# 本脚本是老封面自动化（jcrop 拖拽 + 无幂等），2026-10 实测不稳定、多次确认后封面未写入。
# 现行做法（已实测通过、幂等、真实鼠标点击）：
#   python finalize_draft.py <appmsgid> "<批次名>_封面"     # 设封面 + 原创
# 详见 SKILL.md「Step 7 · 封面」与 set_cover.py。
# ---------------------------------------------------------------------------
# -*- coding: utf-8 -*-
"""自动设置公众号封面（全流程验证版）。

流程：封面区 -> 从图片库选择 -> 选中封面图 -> 下一步 -> 编辑封面(触发裁剪) -> 确认 -> 验证。
约束：全程真实鼠标点击/拖拽，不碰「发表」「保存为草稿」。
用法：python set_cover_auto.py [封面文件名]  默认 wechat_cover.png（须已在图片库中）。
"""
import sys
import json
from playwright.sync_api import sync_playwright

COVER_NAME = sys.argv[1] if len(sys.argv) > 1 else "wechat_cover.png"

def find_editor(b):
    for ctx in b.contexts:
        for cpg in ctx.pages:
            if "appmsg" in cpg.url and "edit" in cpg.url:
                return cpg
    return None

def btn_pos(pg, text, ymax=900):
    return pg.evaluate("""([kw, ymax]) => {
      const els = Array.from(document.querySelectorAll('button')).filter(e =>
        (e.textContent||'').trim() === kw);
      for (const e of els) {
        const r = e.getBoundingClientRect();
        if (r.width > 0 && !e.disabled && r.y < ymax) return {x: r.x + r.width/2, y: r.y + r.height/2};
      }
      return null;
    }""", [text, ymax])

p = sync_playwright().start()
b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
pg = find_editor(b)
if not pg:
    print("FAIL: no editor page"); p.stop(); raise SystemExit
pg.bring_to_front()
pg.wait_for_timeout(800)

# ---- 1. 点封面区 ----
btn = pg.locator("div.select-cover__btn.js_cover_btn_area").first
btn.scroll_into_view_if_needed(timeout=10000)
pg.wait_for_timeout(600)
box = btn.bounding_box()
pg.mouse.click(box["x"] + box["width"]/2, box["y"] + box["height"]/2)
pg.wait_for_timeout(1500)
print("[1] cover area clicked")

# ---- 2. 点「从图片库选择」----
ok = False
for _ in range(12):
    m = pg.evaluate("""() => {
      const els = Array.from(document.querySelectorAll('a.pop-opr__button'));
      for (const e of els) {
        const r = e.getBoundingClientRect();
        if (r.width > 0 && (e.textContent||'').includes('图片库'))
          return {x: r.x + r.width/2, y: r.y + r.height/2};
      }
      return null;
    }""")
    if m:
        pg.mouse.click(m["x"], m["y"]); ok = True; break
    pg.wait_for_timeout(500)
print("[2] library menu clicked:", ok)
if not ok:
    print("RESULT: FAIL@menu"); p.stop(); raise SystemExit

# ---- 3. 等列表渲染并选中封面图 ----
sel = None
for _ in range(30):
    item = pg.evaluate("""(name) => {
      const items = Array.from(document.querySelectorAll('.weui-desktop-img-picker__item'));
      for (const e of items) {
        if ((e.textContent||'').trim() === name) {
          const thumb = e.querySelector('.weui-desktop-img-picker__img-thumb') || e;
          const r = thumb.getBoundingClientRect();
          if (r.width > 0) return {x: r.x + r.width/2, y: r.y + r.height/2};
        }
      }
      return null;
    }""", COVER_NAME)
    if item:
        pg.mouse.click(item["x"], item["y"])
        pg.wait_for_timeout(900)
        sel = pg.evaluate("""() => {
          const s = document.querySelector('.weui-desktop-img-picker__item.selected');
          return s ? (s.textContent||'').trim() : null;
        }""")
        if sel == COVER_NAME:
            break
    pg.wait_for_timeout(1000)
print("[3] selected:", sel)
if sel != COVER_NAME:
    print("RESULT: FAIL@select"); p.stop(); raise SystemExit

# ---- 4. 下一步 ----
nxt = btn_pos(pg, "下一步")
print("[4] next:", bool(nxt))
if not nxt:
    print("RESULT: FAIL@next"); p.stop(); raise SystemExit
pg.mouse.click(nxt["x"], nxt["y"])
pg.wait_for_timeout(3500)

# ---- 5. 编辑封面：找裁剪框，触发一次微拖拽让状态生效 ----
crop = pg.evaluate("""() => {
  const t = Array.from(document.querySelectorAll('*')).filter(e =>
    e.children.length === 0 && (e.textContent||'').trim() === '编辑封面');
  const vt = t.find(e => e.getBoundingClientRect().width > 0);
  if (!vt) return null;
  let dlg = vt;
  for (let i = 0; i < 12 && dlg; i++) {
    dlg = dlg.parentElement;
    if (dlg && dlg.getBoundingClientRect().height > 500) break;
  }
  const all = Array.from(dlg.querySelectorAll('*'));
  // 裁剪方框：带边框 + cursor 可拖拽
  const box = all.find(e => {
    const s = getComputedStyle(e); const r = e.getBoundingClientRect();
    return r.width > 40 && r.height > 40 &&
      (s.cursor.includes('move') || s.cursor.includes('resize') || s.cursor.includes('grab'));
  });
  if (box) {
    const r = box.getBoundingClientRect();
    const s = getComputedStyle(box);
    return {found: true, x: r.x, y: r.y, w: r.width, h: r.height, cursor: s.cursor, cls: (box.className||'').toString().slice(0, 50)};
  }
  return {found: false, bordered: all.filter(e => {
    const s = getComputedStyle(e); const r = e.getBoundingClientRect();
    return r.width > 40 && r.height > 40 && parseFloat(s.borderTopWidth) > 0;
  }).length};
}""")
print("[5] crop box:", json.dumps(crop, ensure_ascii=False))
if crop and crop.get("found"):
    # 微拖拽：中心按下 -> 移 3px -> 回位 -> 松开（触发组件 drag 事件链）
    cx, cy = crop["x"] + crop["w"]/2, crop["y"] + crop["h"]/2
    pg.mouse.move(cx, cy)
    pg.mouse.down()
    pg.mouse.move(cx + 3, cy + 2, steps=5)
    pg.mouse.move(cx, cy, steps=5)
    pg.mouse.up()
    pg.wait_for_timeout(800)
    print("[5] crop nudge done")

# ---- 6. 确认 ----
conf = btn_pos(pg, "确认", ymax=850)
print("[6] confirm:", bool(conf))
if not conf:
    print("RESULT: FAIL@confirm-btn"); p.stop(); raise SystemExit
pg.mouse.click(conf["x"], conf["y"])
pg.wait_for_timeout(4000)

# ---- 7. 验证封面区 ----
res = pg.evaluate("""() => {
  const areas = Array.from(document.querySelectorAll('.js_cover_btn_area'));
  const vis = areas.filter(a => a.getBoundingClientRect().width > 0 && (a.textContent||'').includes('封面'));
  const area = vis[0] || areas[0];
  if (!area) return {set: false, why: 'no area'};
  const img = area.querySelector('img');
  const bgEls = Array.from(area.querySelectorAll('*')).filter(x => getComputedStyle(x).backgroundImage.includes('mmbiz'));
  return {set: !!(img || bgEls.length), hasImg: !!img,
          bgSrc: bgEls.length ? getComputedStyle(bgEls[0]).backgroundImage.slice(30, 90) : null,
          text: (area.textContent||'').trim().slice(0, 16)};
}""")
print("[7] verify:", json.dumps(res, ensure_ascii=False))
print("RESULT:", "SUCCESS" if res.get("set") else "FAIL@verify")
p.stop()
