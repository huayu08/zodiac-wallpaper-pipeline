# -*- coding: utf-8 -*-
"""把封面（或任意图）上传到公众号「素材库 → 图片」，让老板设置封面时能直接从图片库选，省掉本地上传。

用法：
  python upload_to_material.py <图片路径>              # 上传（已存在同名会再传一张，故脚本先查重）
  python upload_to_material.py <图片路径> --force       # 跳过查重，强制上传
  python upload_to_material.py <图片路径> --check       # 只查该图是否已在库里

实测要点（2026-10-30）：
  - 图片库：/cgi-bin/filepage?type=2&begin=0&count=12&token=<TOKEN>&lang=zh_CN
  - 「上传」按钮实际被 <div id="rt_rt_*"><input type=file><label style="opacity:0"> 覆盖（96×36，且有 2 个重叠），
    locator.click() 会被另一个 label 拦截 → 必须取 bounding_box 用 pg.mouse 真实点坐标。
  - 上传完成后页面会**自行刷新**（此时任何 pg.evaluate 都会抛 "Execution context was destroyed"，属正常）。
  - 成功标志：顶部「图片（共 N 条）」N+1，且列表第一张的文件名 = 传入的文件名（公众号**保留原文件名**，不改成"粘贴图片_日期"）。
"""
import sys, os, re, time, json
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"
LIST_URL = ("https://mp.weixin.qq.com/cgi-bin/filepage?type=2&begin=0&count=12"
            "&token=%s&lang=zh_CN")


def find_token(b, fallback=None):
    for c in b.contexts:
        for x in c.pages:
            u = x.url or ""
            if "mp.weixin.qq.com" in u:
                m = re.search(r"token=(\d+)", u)
                if m:
                    return m.group(1)
    return fallback


def read_state(pg, wait_name=None, tries=30):
    """返回 (图片总数, 页面文本里是否出现 wait_name)。
    注意：缩略图**不是 <img>**（是 CSS 背景），所以文件名只能从 body.innerText 读。"""
    body = ""
    for _ in range(tries):
        try:
            body = pg.evaluate("() => document.body.innerText || ''")
            if re.search(r"共\s*[\d,]+\s*条", body):
                break
        except Exception:
            pass
        time.sleep(2)
    m = re.search(r"共\s*([\d,]+)\s*条", body)
    if not m:
        return -1, False
    n = int(m.group(1).replace(",", ""))
    if wait_name is None:
        return n, False
    for _ in range(10):
        if wait_name in body:
            return n, True
        time.sleep(2)
        try:
            body = pg.evaluate("() => document.body.innerText || ''")
        except Exception:
            pass
    return n, wait_name in body


def main():
    args = sys.argv[1:]
    if not args:
        print("usage: upload_to_material.py <image> [--as 库内文件名] [--token T] [--check|--force]")
        return 2
    img = args[0]
    if not os.path.exists(img):
        print("FILE_NOT_FOUND", img); return 2
    token = args[args.index("--token") + 1] if "--token" in args else None
    check_only = "--check" in args
    force = "--force" in args

    # --as：以指定文件名入库（图片库保留原文件名，所以上传前先复制成批次专属名，
    # 既能在库里一眼认出是哪批，也天然避免每批都叫 wechat_cover.png 而互相判重冲突）
    if "--as" in args:
        asname = args[args.index("--as") + 1]
        import shutil
        tmpdir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(img))), "_多余", "_upload")
        os.makedirs(tmpdir, exist_ok=True)
        tmp = os.path.join(tmpdir, asname)
        shutil.copy(img, tmp)
        img = tmp
    base = os.path.basename(img)

    p = sync_playwright().start()
    b = p.chromium.connect_over_cdp(CDP, timeout=120000)
    ctx = b.contexts[0]
    token = find_token(b, token)
    if not token:
        print("NO_TOKEN"); p.stop(); return 3

    pg = ctx.new_page()
    pg.set_viewport_size({"width": 1440, "height": 1000})
    pg.goto(LIST_URL % token, wait_until="domcontentloaded", timeout=60000)
    before, exists = read_state(pg, wait_name=base)
    print("COUNT_BEFORE", before, "| 已有同名:", exists)
    if before < 0:
        print("CANNOT_READ_LIBRARY → 中止（读不到图片库状态时绝不上传，避免重复堆积）")
        pg.close(); p.stop(); return 5

    # 查重：库里已有同名文件就不再传（避免图片库堆重复）
    if exists and not force:
        print("ALREADY_EXISTS", base, "→ 跳过上传（要强制重传加 --force）")
        pg.close(); p.stop(); return 0
    if check_only:
        pg.close(); p.stop(); return 0

    box = (pg.locator("div[id^=rt_rt_] label").first.bounding_box()
           or pg.locator("button:has-text('上传')").first.bounding_box())
    print("UPLOAD_BTN", box)
    cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2

    with pg.expect_file_chooser(timeout=20000) as fc_info:
        pg.mouse.move(cx, cy)
        time.sleep(0.2)
        pg.mouse.down()
        time.sleep(0.12)
        pg.mouse.up()
    fc_info.value.set_files(os.path.abspath(img))
    print("FILE_SET", base)

    # 上传后页面会自己刷新 → 等它刷新完再重新读状态（evaluate 抛错属正常，已在 read_state 里吞掉）
    time.sleep(8)
    after, _ = read_state(pg)
    if after <= before:
        try:
            pg.reload(wait_until="domcontentloaded", timeout=60000)
        except Exception:
            pass
        after, _ = read_state(pg)

    ok = after > before
    print("COUNT_AFTER", after, "| +%d" % (after - before))
    print("RESULT", "UPLOADED" if ok else "FAILED", "| 文件名", base)
    try:
        out_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(img))), "_多余")
        os.makedirs(out_dir, exist_ok=True)
        pg.screenshot(path=os.path.join(out_dir, "material_after_upload.png"))
    except Exception:
        pass
    pg.close(); p.stop()
    return 0 if ok else 4


if __name__ == "__main__":
    sys.exit(main())
