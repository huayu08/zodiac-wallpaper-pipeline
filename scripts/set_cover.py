# -*- coding: utf-8 -*-
"""给已存草稿自动设置封面（从图片库选，全真人行为：真实鼠标点击）。

用法：
    python set_cover.py <appmsgid> "<图片库里封面文件名前缀>"
例：
    python set_cover.py 100014276 "B5_新兰樱花季"

流程：打开草稿 → hover 封面遮罩 → 点「从图片库选择」→ 按文件名点卡片
      → 下一步 → 确认 → 保存为草稿 → 重载复核封面 url。
红线：只点封面相关按钮，绝不碰「发表 / 群发」。
"""
import os, re, sys, time, json
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"


def _resolve_token():
    """token 不能硬编码（公众号 token 会轮换，2026-11-06 就换过一次）。
    优先级：环境变量 MP_TOKEN → 已打开的草稿页 URL → 首页 URL。"""
    t = os.environ.get("MP_TOKEN", "").strip()
    if t:
        return t
    try:
        p0 = sync_playwright().start()
        b0 = p0.chromium.connect_over_cdp(CDP, timeout=120000)
        for c in b0.contexts:
            for x in c.pages:
                u = x.url or ""
                if "appmsgid=" in u:
                    m = re.search(r"token=(\d+)", u)
                    if m:
                        p0.stop()
                        return m.group(1)
        for c in b0.contexts:
            for x in c.pages:
                m = re.search(r"cgi-bin/home.*token=(\d+)", x.url or "")
                if m:
                    p0.stop()
                    return m.group(1)
        p0.stop()
    except Exception:
        pass
    return ""


TOKEN = _resolve_token()

BOX = """(sel) => {
  const e = [...document.querySelectorAll(sel)] .find(x => x.getBoundingClientRect().height > 0);
  if (!e) return null;
  const r = e.getBoundingClientRect();
  return { x: r.x + r.width / 2, y: r.y + r.height / 2 };
}"""

# 2026-12-04（坑）：图片库弹窗列表是**懒渲染**，sleep(6) 时 innerText 常还是空的
# （实测 .weui-desktop-img-picker__img-title 存在但 innerText 取不到内容）→ 改为轮询 +
# textContent 双判定 + 必须可见(height>0)，最多等 25s。
CENTER = """(name) => {
  const t = [...document.querySelectorAll('.weui-desktop-img-picker__img-title')]
      .find(e => {
        const s = ((e.textContent || '').trim() + ' ' + (e.innerText || '').trim());
        return s.includes(name) && e.getBoundingClientRect().height > 0;
      });
  if (!t) return null;
  const card = t.closest('.weui-desktop-img-picker__item') || t.parentElement;
  const r = card.getBoundingClientRect();
  return { x: r.x + r.width / 2, y: r.y + Math.min(50, r.height / 2), w: Math.round(r.width), h: Math.round(r.height) };
}"""


def wait_card(pg, name, timeout=25):
    """轮询等图片库卡片渲染出来（懒渲染，标题前几百毫秒是空的）。"""
    end = time.time() + timeout
    while time.time() < end:
        c = pg.evaluate(CENTER, name)
        if c:
            return c
        time.sleep(1.2)
    return None


TAB_MY = """() => {
  const e = [...document.querySelectorAll('.weui-desktop-tab__nav a, .weui-desktop-tab__nav li, a, span')]
    .find(x => (x.innerText || '').trim().startsWith('我的图片') && x.getBoundingClientRect().height > 0);
  if (!e) return null;
  const r = e.getBoundingClientRect();
  return { x: r.x + r.width / 2, y: r.y + r.height / 2, t: (e.innerText || '').trim() };
}"""


def switch_group(pg, gname):
    """切图片库分组 tab。2026-12-06 固化：

    图片库侧栏分组是 `a.weui-desktop-menu__link`，**必须 locator 真实点击**；
    且「我的图片」这一 tab 在本浏览器实例里会渲染**陈旧缓存列表**（点了 link_current 已变，
    列表却仍是旧 12 张），新上传的图只会出现在「未分组」分组的第一位。
    → 按文件名找不到时，依次切 [我的图片, 未分组] 并**校验 link_current 真的换了**。
    """
    try:
        link = pg.locator('a.weui-desktop-menu__link', has_text=gname).first
        if link.count() == 0:
            print("  分组不存在：%s" % gname)
            return False
        link.scroll_into_view_if_needed(timeout=5000)
        link.click(timeout=8000)
        time.sleep(5)
        cur = pg.evaluate("() => (document.querySelector('a.weui-desktop-menu__link_current')||{innerText:''}).innerText.trim()")
        ok = gname in cur
        print("  切到「%s」→ current=%s %s" % (gname, cur[:24], "OK" if ok else "（未生效）"))
        return ok
    except Exception as e:
        print("  切组异常 %s: %s" % (gname, str(e)[:70]))
        return False


def find_in_groups(pg, name):
    """在「我的图片 / 未分组」两个分组里按文件名找封面卡片。"""
    card = wait_card(pg, name, 15)
    if card:
        return card
    for g in ("我的图片", "未分组"):
        switch_group(pg, g)
        card = wait_card(pg, name, 20)
        if card:
            print("  在「%s」里命中" % g)
            return card
    return None


def click_text(pg, text, tag=""):
    """点文本按钮。

    2026-12-01 固化（暗夜蓝牡丹批次实测）：
    「编辑封面」弹窗里的「确认」用 pg.mouse.click(x, y) 纯坐标点击**会被透明层吞掉**——
    调用返回成功、弹窗不关、封面静默不生效，随后 reload 复核恒为 COVER_MISSING，
    而主流程仍打印 DRAFT_FINISHED_OK（假成功）。同坐标改用 locator.click 立刻生效。
    原因：locator.click 带遮挡检查(hit-test)+自动滚动，mouse.click 直接投坐标。
    → 所有按钮优先 locator.click，失败才回退坐标点击。
    """
    try:
        loc = pg.get_by_text(text, exact=True)
        n = loc.count()
        for i in range(n - 1, -1, -1):   # 倒序：弹窗按钮通常排在页面隐藏模板之后
            try:
                if loc.nth(i).is_visible():
                    loc.nth(i).click(timeout=6000)
                    return {"via": "locator", "idx": i, "n": n}
            except Exception:
                continue
    except Exception:
        pass

    box = pg.evaluate("""(t) => {
      const cands = [...document.querySelectorAll('button,a,span,div')]
        .filter(x => (x.innerText || '').trim() === t && x.getBoundingClientRect().height > 0)
        .filter(x => getComputedStyle(x).visibility !== 'hidden');
      const e = cands[cands.length - 1];   // 取最后一个（弹窗里的），不是页面顶部隐藏模板
      if (!e) return null;
      const r = e.getBoundingClientRect();
      return { x: r.x + r.width / 2, y: r.y + r.height / 2 };
    }""", text)
    if not box:
        raise SystemExit("找不到按钮：%s%s" % (text, tag))
    pg.mouse.click(box["x"], box["y"])
    return box


def main():
    appmsgid = sys.argv[1]
    name = sys.argv[2]
    url = ("https://mp.weixin.qq.com/cgi-bin/appmsg?t=media/appmsg_edit&action=edit"
           "&type=77&appmsgid=%s&token=%s&lang=zh_CN" % (appmsgid, TOKEN))

    with sync_playwright() as p:
        b = p.chromium.connect_over_cdp(CDP, timeout=120000)
        ctx = b.contexts[0]
        pg = next((x for x in ctx.pages if "appmsgid=" + appmsgid in (x.url or "")), None)
        if pg is None:
            pg = ctx.new_page()
            pg.goto(url, wait_until="domcontentloaded")
            time.sleep(9)
        pg.bring_to_front()
        time.sleep(1)
        print("[0] 编辑页:", pg.url[:80])
        print("[0] 标题:", pg.evaluate("() => (document.querySelector('#title')||{}).value || ''"))

        # 已有封面则先说明
        has = pg.evaluate("""() => {
          const e = [...document.querySelectorAll('.js_cover_preview_new')].find(x => x.getBoundingClientRect().height > 0);
          return e ? (getComputedStyle(e).backgroundImage || '').slice(0, 60) : '';
        }""")
        print("[0] 现有封面:", has or "（空）")

        # 幂等：已有封面直接跳过（要换封面加 --force）
        if has and "--force" not in sys.argv:
            print("RESULT COVER_ALREADY  (已有封面，跳过；要重设加 --force)")
            return

        # 1) 滚到封面区并在遮罩上 hover，弹出菜单（不滚动时遮罩常在 viewport 外，鼠标移过去无效）
        loc = pg.locator(".select-cover__btn.js_cover_btn_area").first
        try:
            loc.scroll_into_view_if_needed(timeout=8000)
            time.sleep(1)
        except Exception as e:
            print("[1] 滚动失败（继续尝试）:", str(e)[:60])
        mask = None
        bb = loc.bounding_box()
        if bb:
            mask = {"x": bb["x"] + bb["width"] / 2, "y": bb["y"] + bb["height"] / 2}
        if not mask:
            raise SystemExit("找不到封面遮罩")
        pg.mouse.move(mask["x"], mask["y"])
        time.sleep(1.8)
        print("[1] 菜单可见:", pg.locator(".js_cover_null_pop").first.is_visible())

        # 2) 从图片库选择
        # 2026-11-28（坑）: 已有封面时悬浮菜单不再挂在 .js_cover_null_pop 下，
        # 只认这个前缀会误报「菜单未出现」→ 兜底用全局 a.js_imagedialog。
        item = pg.evaluate(BOX, ".js_cover_null_pop a.js_imagedialog") or \
            pg.evaluate(BOX, "a.js_imagedialog")
        if not item:
            pg.mouse.click(mask["x"], mask["y"])
            time.sleep(1.8)
            item = pg.evaluate(BOX, ".js_cover_null_pop a.js_imagedialog") or \
                pg.evaluate(BOX, "a.js_imagedialog")
        if not item:
            raise SystemExit("菜单未出现，找不到「从图片库选择」")
        pg.mouse.click(item["x"], item["y"])
        time.sleep(6)
        print("[2] 已打开图片库弹窗")
        time.sleep(3)

        # 3) 按文件名点封面卡片（可能在「最近使用」第一页；找不到就翻页找）
        card = wait_card(pg, name)
        for _ in range(6):
            if card:
                break
            nxt = pg.evaluate("""() => {
              const e = [...document.querySelectorAll('button,a')]
                .find(x => (x.innerText || '').trim() === '下一页' && x.getBoundingClientRect().height > 0);
              if (!e || e.disabled === true || (e.className || '').toString().includes('disabled')) return null;
              const r = e.getBoundingClientRect();
              return { x: r.x + r.width / 2, y: r.y + r.height / 2 };
            }""")
            if not nxt:
                break
            pg.mouse.click(nxt["x"], nxt["y"])
            time.sleep(3)
            card = wait_card(pg, name)
        if not card:
            # 2026-11-22 实测：upload_to_material 刚上传的图**不在「最近使用」**
            # （最近使用 = 被引用过的图）→ 切分组再找一次。
            # 2026-12-06 修正：「我的图片」tab 在本实例渲染**陈旧缓存列表**（12 张旧粘贴图），
            # 新上传图只出现在「未分组」第一位 → 按 [我的图片, 未分组] 依次找且校验 tab 真切换。
            print("[3a] 最近使用里没有 → 依次切分组再找")
            card = find_in_groups(pg, name)
        if not card:
            raise SystemExit("图片库里找不到含「%s」的图" % name)
        print("[3] 命中卡片:", card)
        # 2026-12-06：优先 locator 点击（带遮挡检查），坐标点击仅兜底
        _clicked = False
        try:
            _t = pg.locator(".weui-desktop-img-picker__img-title", has_text=name).first
            _t.click(timeout=8000)
            _clicked = True
        except Exception as _e:
            print("  locator 点卡片失败，回退坐标：%s" % str(_e)[:60])
        if not _clicked:
            pg.mouse.click(card["x"], card["y"])
        time.sleep(1.8)
        _sel = pg.evaluate("""() => (document.querySelector('.weui-desktop-img-picker__item-selected, [class*=item][class*=current]')||{className:''}).className || ''""")
        print("  选中态:", str(_sel)[:60] or "（未检出）")

        # 4) 下一步 → 5) 确认
        click_text(pg, "下一步")
        time.sleep(3.5)
        print("[4] 已进入裁剪确认")
        click_text(pg, "确认")
        time.sleep(5)
        print("[5] 已确认封面")

        # 6) 保存为草稿
        click_text(pg, "保存为草稿")
        time.sleep(5)
        print("[6] 已点保存为草稿")

        # 7) 重载复核
        pg.reload(wait_until="domcontentloaded")
        time.sleep(9)
        chk = pg.evaluate("""() => {
          const e = [...document.querySelectorAll('.js_cover_preview_new')].find(x => x.getBoundingClientRect().height > 0);
          return { title: (document.querySelector('#title')||{}).value || '',
                   cover: e ? (getComputedStyle(e).backgroundImage || '') : '' };
        }""")
        print("[7] 复核:", json.dumps(chk, ensure_ascii=False))
        print("RESULT", "COVER_SET_OK" if chk["cover"] else "COVER_MISSING")


if __name__ == "__main__":
    main()
