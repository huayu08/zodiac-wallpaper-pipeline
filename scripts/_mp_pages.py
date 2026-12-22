# -*- coding: utf-8 -*-
"""公众号页面体检 / 残留编辑页清理（只读优先）。

解决什么（2026-09-24 实测坑）：
  `verify_draft.py` / `finish_draft.py` 的 `find_editor()` 取「第一个 URL 含 appmsg_edit 的页」。
  但浏览器里常残留**上一批次**的编辑页（保存后正文被重置为 0 图）。若它排在前面，
  verify 会把旧页当成当前批次 → 误报「正文 0 图 / 标题不符」的假 FAIL。
  反之 `rebuild_draft_body.py` 只扫 `browser.contexts[0]`，与上面遍历全部 context 的脚本行为不一致。

用法：
  python _mp_pages.py                 # 只读：列出所有 context 的 mp 页面（标题 / qpic 图数 / URL）
  python _mp_pages.py --close-old     # 关闭「标题不含本批标题」的 appmsg_edit 页（保守清理）
  python _mp_pages.py --close-old --keep 100012774   # 额外保留指定 appmsgid

红线：只做 close，绝不在页面里点任何按钮（坑㉙：编辑器页探索式点击曾导致误发表）。
"""
import os
import re
import sys
import glob
import argparse
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"
ASSETS_ROOT = r"F:\WorkBuddyAssets\12星座壁纸"


def latest_title():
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


def page_info(pg):
    try:
        return pg.evaluate("""() => {
            const t = document.querySelector('#title');
            const pms = document.querySelectorAll('div.ProseMirror');
            const pm = pms[pms.length - 1];
            const imgs = pm ? Array.from(pm.querySelectorAll('img')).filter(i => (i.src||'').includes('qpic.cn')) : [];
            return { title: t ? t.value : '', qpic: imgs.length, pm: pms.length };
        }""")
    except Exception as e:
        return {"title": "", "qpic": -1, "pm": 0, "err": str(e)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--close-old", action="store_true")
    ap.add_argument("--keep", default=None, help="额外保留的 appmsgid")
    args = ap.parse_args()

    want = latest_title()
    print("本批标题: %s" % (want or "(未找到)"))
    print("模式: %s" % ("清理" if args.close_old else "只读"))

    p = sync_playwright().start()
    b = p.chromium.connect_over_cdp(CDP, timeout=120000)
    print("contexts =", len(b.contexts))
    closed = []
    for ci, ctx in enumerate(b.contexts):
        for pi, pg in enumerate(list(ctx.pages)):
            u = pg.url
            if "mp.weixin.qq.com" not in u:
                continue
            it = page_info(pg)
            is_edit = "appmsg_edit" in u
            kind = "EDIT" if is_edit else "PAGE"
            mid = re.search(r"appmsgid=(\d+)", u)
            print("  [ctx%d pg%d] %-4s qpic=%-3s title=%r appmsgid=%s\n              %s"
                  % (ci, pi, kind, it.get("qpic"), (it.get("title") or "")[:36],
                     mid.group(1) if mid else "-", u[:105]))
            if not args.close_old or not is_edit:
                continue
            tv = (it.get("title") or "").strip()
            if args.keep and args.keep in u:
                print("              → 保留（--keep 命中）")
                continue
            if want and (tv == want or tv in want or want in tv):
                print("              → 保留（本批编辑页）")
                continue
            pg.close()
            closed.append(u[:80])
    print("CLOSED %d 个残留编辑页: %s" % (len(closed), closed))
    p.stop()


if __name__ == "__main__":
    main()
