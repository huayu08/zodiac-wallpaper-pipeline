# -*- coding: utf-8 -*-
"""给某篇草稿声明「文字原创」并保存。

用法：
    python set_original.py <appmsgid>

行为：
  1. 若该篇已声明原创 → 打印 RESULT ORIGINAL_ALREADY 并退出 0（幂等）
  2. 滚到「原创」设置组 → 点「未声明」开关 → 弹窗
  3. 确保「文字原创」选中、同意协议勾选（都已是默认态，只做校验+补勾）
  4. 点「确定」→ 状态变「文字原创」→ 点「保存为草稿」→ reload 复核
  5. 成功打印 RESULT ORIGINAL_SET_OK

红线：只点「确定」「保存为草稿」，绝不点「发表」。
"""
import sys, json, time
from playwright.sync_api import sync_playwright

AID = sys.argv[1]

BOX = """([sel, txt]) => {
  const vis = e => { const r = e.getBoundingClientRect(); return e.offsetParent !== null && r.height > 0; };
  const els = [...document.querySelectorAll(sel)].filter(vis);
  const e = txt ? els.find(x => (x.innerText||'').trim() === txt) : els[0];
  if (!e) return null;
  const r = e.getBoundingClientRect();
  return {x: r.x + r.width/2, y: r.y + r.height/2};
}"""

STATE = """() => {
  const g = document.querySelector('div#js_original');
  const open = document.querySelector('#js_original_open');
  const t = g ? (g.innerText || '') : '';
  return {
    txt: t.trim().slice(0, 120),
    origined: !!(open && getComputedStyle(open).display !== 'none'),
    declared: /文字原创|图片原创/.test(t)
  };
}"""


def click(pg, sel, txt=None):
    b = pg.evaluate(BOX, [sel, txt])
    if not b:
        return False
    pg.mouse.click(b["x"], b["y"])
    return True


with sync_playwright() as p:
    br = p.chromium.connect_over_cdp("http://127.0.0.1:9222", timeout=120000)
    ctx = br.contexts[0]
    pg = next((x for x in ctx.pages if ("appmsgid=%s" % AID) in (x.url or "")), None)
    if pg is None:
        raise SystemExit("找不到 appmsgid=%s 的编辑页" % AID)
    pg.bring_to_front()
    pg.wait_for_timeout(800)

    st = pg.evaluate(STATE)
    if st["origined"] and st["declared"]:
        print("RESULT ORIGINAL_ALREADY  %s" % st["txt"].replace("\n", " | "))
        p.stop()
        sys.exit(0)

    # 1) 滚到原创组并点「未声明」
    pg.locator("#js_original").first.scroll_into_view_if_needed(timeout=8000)
    pg.wait_for_timeout(1200)
    ok = click(pg, "#js_original .origined__area-new.js_original_type[style*='display: flex'] .js_original_apply.js_edit_ori")
    if not ok:
        ok = click(pg, "#js_original .js_original_apply.js_edit_ori")
    if not ok:
        raise SystemExit("找不到「未声明」开关")
    print("[1] 已点开关，等弹窗")

    # 2) 等弹窗
    dlg = None
    for _ in range(20):
        pg.wait_for_timeout(400)
        has = pg.evaluate("""() => {
          const d=[...document.querySelectorAll('.weui-desktop-dialog')].filter(e=>e.offsetParent!==null);
          return d.length>0 && /声明类型/.test(d[d.length-1].innerText||'');
        }""")
        if has:
            dlg = True
            break
    if not dlg:
        raise SystemExit("原创弹窗没出现")
    print("[2] 弹窗已开")

    # 3) 选「文字原创」
    if click(pg, ".weui-desktop-dialog .weui-desktop-radio-label", "文字原创"):
        pg.wait_for_timeout(300)
    # 4) 协议
    # 🔴 2026-12-04 坑（本批实测）：原代码取弹窗内**第一个** checkbox —— 那是「赞赏」开关，
    #    不是协议框。结果『确定』点了没反应、弹窗不关、原创永远「未声明」。
    #    必须精确取 `input.weui-desktop-form__checkbox`（协议），且它常落在视口外
    #    （Locator.check 会报 "Element is outside of the viewport"），要先滚动再点它的 <i> 图标。
    proto = pg.evaluate("""() => {
      const d=[...document.querySelectorAll('.weui-desktop-dialog')].filter(e=>e.offsetParent!==null).pop();
      if(!d) return null;
      const c=d.querySelector('input.weui-desktop-form__checkbox');
      if(!c) return null;
      const ic=c.nextElementSibling || c;
      const r=ic.getBoundingClientRect();
      return {on: !!c.checked, x:r.x+Math.max(4,r.width/2), y:r.y+Math.max(4,r.height/2), h:r.height};
    }""")
    if proto is None:
        print("[3] ⚠️ 没找到协议复选框")
    elif proto["on"]:
        print("[3] 协议已勾选")
    else:
        if proto["h"] < 1 or proto["y"] < 0 or proto["y"] > 900:
            try:
                pg.locator(".weui-desktop-dialog label.weui-desktop-form__check-label").last \
                  .scroll_into_view_if_needed(timeout=6000)
                pg.wait_for_timeout(800)
            except Exception:
                pass
            proto = pg.evaluate("""() => {
              const d=[...document.querySelectorAll('.weui-desktop-dialog')].filter(e=>e.offsetParent!==null).pop();
              const c=d.querySelector('input.weui-desktop-form__checkbox');
              const ic=c.nextElementSibling || c;
              const r=ic.getBoundingClientRect();
              return {on: !!c.checked, x:r.x+Math.max(4,r.width/2), y:r.y+Math.max(4,r.height/2), h:r.height};
            }""") or proto
        pg.mouse.click(proto["x"], proto["y"])
        pg.wait_for_timeout(700)
        now = pg.evaluate("""() => {
          const d=[...document.querySelectorAll('.weui-desktop-dialog')].filter(e=>e.offsetParent!==null).pop();
          const c=d? d.querySelector('input.weui-desktop-form__checkbox') : null;
          return c? !!c.checked : null;
        }""")
        print("[3] 补勾协议 → checked=%s" % now)
        if now is not True:
            raise SystemExit("协议没勾上，点「确定」会无效（需人工确认）")

    # 5) 确定
    # 2026-12-04：优先 locator.click（带遮挡检查）；坐标点击会被透明层吞掉。
    ok_det = False
    try:
        pg.locator(".weui-desktop-dialog button.weui-desktop-btn_primary", has_text="确定") \
          .last.click(timeout=6000)
        ok_det = True
    except Exception:
        pass
    if not ok_det:
        if not click(pg, ".weui-desktop-dialog button", "确定"):
            if not click(pg, ".weui-desktop-dialog .weui-desktop-btn", "确定"):
                raise SystemExit("找不到「确定」")
    pg.wait_for_timeout(4500)
    st = pg.evaluate(STATE)
    print("[4] 提交后状态:", st["txt"].replace("\n", " | "))
    if not st["declared"]:
        raise SystemExit("原创声明未生效，请人工确认（可能触发了额外校验）")

    # 6) 保存为草稿（精确文案，绝不碰「发表」）
    if not click(pg, "button, a, .weui-desktop-btn, span", "保存为草稿"):
        raise SystemExit("找不到「保存为草稿」")
    pg.wait_for_timeout(5000)
    print("[5] 已保存")

    # 7) reload 复核
    pg.reload(wait_until="domcontentloaded")
    pg.wait_for_timeout(9000)
    st = pg.evaluate(STATE)
    print("[6] 复核:", st["txt"].replace("\n", " | "))
    if st["origined"] and st["declared"]:
        print("RESULT ORIGINAL_SET_OK")
    else:
        raise SystemExit("reload 后原创状态丢失")
