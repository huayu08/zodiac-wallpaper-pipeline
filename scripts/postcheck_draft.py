# -*- coding: utf-8 -*-
"""保存后独立复核（Step 7c）：新开标签页加载「已保存的草稿」，只读核对。

为什么不用原来的编辑器页：点「保存为草稿」后编辑器 DOM 会被重置（坑⑪/㉛e），不能同页复核。
为什么不用预览页：草稿标题 href 是 javascript:void(0)，点开是 `/s?__biz=...` 临时预览页，
  但该页面会自行关闭，不稳定；且正文在 iframe 里异步渲染。
**最稳的做法**：从当前编辑器 URL 取 `appmsgid`，新开一页用同一 URL 打开 —— 加载的就是这份草稿。

用法：
   python postcheck_draft.py [--layout grid|long]
   grid（默认，2026-10-27 起）= 4 行 × 3 列、图间无字、末尾一句互动引导
   long = 旧版 12 张全宽图 + 12 条认领文案 + 文末三段式
"""
import os
import re
import sys
import glob
import argparse
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"
ASSETS_ROOT = r"F:\WorkBuddyAssets\12星座壁纸"
ZOD = ["白羊", "金牛", "双子", "巨蟹", "狮子", "处女", "天秤", "天蝎", "射手", "摩羯", "水瓶", "双鱼"]

_ap = argparse.ArgumentParser()
_ap.add_argument("--layout", choices=["grid", "long"], default="grid")
_ap.add_argument("--count", type=int, default=12,
                 help="正文壁纸张数（2026-12-10 补：老板定稿正文用 6 张，原脚本硬编码 12 会误报 FAIL）")
_ap.add_argument("--appmsgid", default=None,
                 help="指定要复核的草稿 appmsgid。不传时按「本批标题」匹配编辑页，"
                      "匹配不到再退回第一个 appmsg_edit（2026-11-07 修：原来直接取第一个，"
                      "会复核到别人正在编辑的草稿 → 假 FAIL，坑㊿ 变形）")
_ARGS = _ap.parse_args()
LAYOUT = _ARGS.layout
EXPECT_N = _ARGS.count


def expected_title():
    dirs = [d for d in glob.glob(os.path.join(ASSETS_ROOT, "*"))
            if os.path.isdir(d) and not os.path.basename(d).startswith("_")]
    if not dirs:
        return ""
    batch = max(dirs, key=os.path.getmtime)
    for fp in glob.glob(os.path.join(batch, "标题_*.md")):
        with open(fp, encoding="utf-8") as f:
            for line in f:
                s = line.strip().strip("*").strip()
                if s and not s.startswith("#"):
                    return s
    return ""


JS_DUMP = """() => {
  const pms = document.querySelectorAll('div.ProseMirror');
  const pm = pms[pms.length - 1];
  if (!pm) return {err: 'no-edit-area'};
  const imgs = [...pm.querySelectorAll('img')].filter(i => (i.src || '').includes('qpic.cn'));
  const ratios = imgs.map(i => (i.naturalWidth && i.naturalHeight)
      ? +(i.naturalWidth / i.naturalHeight).toFixed(2) : 0);
  const rows = (function(){
      // 每格内有微信插入的 0 宽占位 <img>（src 空）→ 只数 qpic 图，并剔除嵌套 flex 父级
      const qn = el => [...el.querySelectorAll('img')].filter(i => (i.src||'').includes('qpic.cn')).length;
      const isFlex = el => el && getComputedStyle(el).display === 'flex';
      return [...pm.querySelectorAll('section')]
          .filter(s => isFlex(s) && qn(s) > 0)
          .filter(s => { let a = s.parentElement;
              while (a && a !== pm) { if (a.tagName === 'SECTION' && isFlex(a)) return false; a = a.parentElement; }
              return true; })
          .map(qn);
  })();
  return {
    qpic: imgs.length,
    uniqSrc: new Set(imgs.map(i => i.src)).size,
    wide: ratios.filter(r => r > 1.5).length,
    ratios: ratios,
    rows: rows,
    text: pm.innerText || '',
    title: (document.querySelector('#title') || {}).value || '',
    author: (document.querySelector('#author') || {}).value || '',
    bodyAuthor: (document.body.innerText.match(/作者[:：]\\s*(\\S+)/) || [])[1] || ''
  };
}"""

p = sync_playwright().start()
b = p.chromium.connect_over_cdp(CDP, timeout=120000)
ctx = b.contexts[0]

edit_url = None
_exp_title = expected_title()
_cands = []
for x in ctx.pages:
    if "appmsg_edit" in (x.url or ""):
        _cands.append(x.url)

if _ARGS.appmsgid:
    for u in _cands:
        if "appmsgid=%s" % _ARGS.appmsgid in u:
            edit_url = u
            break
    if not edit_url:
        print("NO_PAGE_FOR_APPMSGID=%s（该草稿的编辑页没开着，请先在草稿箱点开它）" % _ARGS.appmsgid)
        raise SystemExit(1)
else:
    # 优先按标题匹配，避免复核到别人/上一批的残页
    if _exp_title:
        for u in _cands:
            for x in ctx.pages:
                if x.url == u:
                    try:
                        tv = x.evaluate("() => (document.querySelector('#title')||{}).value || ''")
                    except Exception:
                        tv = ""
                    if tv and tv.strip() == _exp_title.strip():
                        edit_url = u
                        break
            if edit_url:
                break
    if not edit_url and len(_cands) == 1:
        edit_url = _cands[0]
    if not edit_url:
        print("MULTI_EDIT_PAGES %d 且无标题匹配 → 拒绝猜测复核对象。请用 --appmsgid 指定。"
              % len(_cands))
        for u in _cands:
            print("   ", u[:110])
        raise SystemExit(1)
if not edit_url or "appmsgid=" not in edit_url:
    print("NO_APPMSGID：请在公众号编辑器里保存过草稿后再跑（需要带 appmsgid 的编辑页 URL）")
    raise SystemExit(1)
print("复核对象 appmsgid=%s" % re.search(r"appmsgid=(\d+)", edit_url).group(1))

exp = expected_title()
print("期望标题: %s" % exp)

pg = ctx.new_page()
pg.set_viewport_size({"width": 1440, "height": 960})
try:
    pg.goto(edit_url, wait_until="domcontentloaded", timeout=60000)
    # 编辑器正文是异步渲染的：轮询最多 45 秒等 qpic 图出现，别用固定等待
    import time
    r = None
    deadline = time.time() + 45
    while time.time() < deadline:
        pg.wait_for_timeout(2500)
        try:
            r = pg.evaluate(JS_DUMP)
        except Exception:
            continue
        if r and not r.get("err") and r.get("qpic", 0) > 0:
            break
    if r is None:
        r = pg.evaluate(JS_DUMP)
finally:
    try:
        pg.close()
    except Exception:
        pass

if r.get("err"):
    print("复核失败：%s" % r["err"])
    raise SystemExit(1)

t = r["text"]
miss = [z for z in ZOD if z not in t]
checks = [
    ("① 保存引导", "保存图片"), ("① 保存引导", "设为壁纸"),
    ("② 朋友圈扩散", "朋友圈"), ("② 朋友圈扩散", "猜我哪个星座"),
    ("③ 关注沉淀", "设为星标"), ("③ 关注沉淀", "每周三"),
]
fails = []
print("\n=== 独立复核（读取已保存草稿）===")
ok_img = (r["qpic"] == EXPECT_N and r["uniqSrc"] == EXPECT_N and r["wide"] == 0)
print("正文图 : qpic=%d 唯一=%d 横图=%d  %s"
      % (r["qpic"], r["uniqSrc"], r["wide"], "OK" if ok_img else "✗（应 %d/%d/0）" % (EXPECT_N, EXPECT_N)))
if not ok_img:
    fails.append("正文图")
print("比例   : %s" % (r["ratios"] if r["ratios"] else "-"))
t_ok = bool(exp) and exp[:16] in (r["title"] or "")
print("标题   : %s  %s" % ((r["title"] or "")[:40], "OK" if t_ok else "✗"))
if not t_ok:
    fails.append("标题")
a_ok = "关注" in (r["author"] or "") or "关注" in (r["bodyAuthor"] or "")
print("作者   : %s / %s  %s" % (r["author"], r["bodyAuthor"], "OK" if a_ok else "✗"))
if not a_ok:
    fails.append("作者")
if LAYOUT == "grid":
    # 宫格版：不要求 12 条认领文案；要求每行 3 张、正文几乎无字
    n = r["qpic"]
    expect_rows = [3] * (n // 3)
    if n % 3:
        expect_rows.append(n % 3)
    rows_ok = (r.get("rows") == expect_rows)
    print("每行张数: %s  期望 %s  %s" % (r.get("rows"), expect_rows, "OK" if rows_ok else "✗"))
    if not rows_ok:
        fails.append("每行张数")
    txt_len = len((t or "").strip())
    txt_ok = txt_len <= 80
    print("正文文字: %d 字（宫格版应 ≤80）  %s" % (txt_len, "OK" if txt_ok else "✗"))
    if not txt_ok:
        fails.append("图间夹文字")
else:
    print("12星座 : %s" % ("OK" if not miss else "✗ 缺 %s" % miss))
    if miss:
        fails.append("星座文案")
    for name, kw in checks:
        ok = kw in t
        print("%-14s %-12s %s" % (name, kw, "OK" if ok else "✗"))
        if not ok:
            fails.append("%s" % name)

print("\nPOSTCHECK_%s" % ("PASS" if not fails else "FAIL: " + ", ".join(fails)))
p.stop()
sys.exit(0 if not fails else 2)
