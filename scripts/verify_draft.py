"""强制校验草稿正文（固化流程 Step 7 验收，必须跑）。

两种版式（--layout，默认 grid）：
  grid（2026-10-27 起默认）：4 行 × 3 列 = 12 张图、图与图之间零文字、末尾仅一句互动引导（22 字）。
      校验项：去重后 qpic 图=12、每张竖幅(0.30~0.65)、每行恰 3 张、
              正文文字 ≤80 字（超了说明串成长图版）、标题、作者。
  long（旧版，仅回退时用）：12 张全宽图 + 12 条认领星座文案 + 文末三段式。

通用：正文 qpic 图片恰好 12 张 / 无横图误入（ratio>1.5 即判封面混入）/ 标题 / 作者。
任意一项不通过 → 打印 FAIL 并 exit(1)；全通过 → 打印 PASS exit(0)。

用法：
   python verify_draft.py [--batch <批次文件夹>] [--layout grid|long]
"""
import os, glob, re, sys, argparse
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"
ASSETS_ROOT = r"F:\WorkBuddyAssets\12星座壁纸"
AUTHOR = "关注👉"
SIGNS = ["白羊座","金牛座","双子座","巨蟹座","狮子座","处女座",
         "天秤座","天蝎座","射手座","摩羯座","水瓶座","双鱼座"]

WALL_MIN, WALL_MAX = 0.30, 0.65
STRAY_RATIO = 1.5   # 超过即疑似封面/横图误入


def find_latest_batch():
    # 与 rebuild_draft_body.py 保持一致：排除 _ 开头的整理/暂存目录，否则会被误选成批次
    dirs = [d for d in glob.glob(os.path.join(ASSETS_ROOT, "*"))
            if os.path.isdir(d) and not os.path.basename(d).startswith(("_", "archive"))]
    return max(dirs, key=os.path.getmtime) if dirs else None


def find_editor(browser):
    for ctx in browser.contexts:
        for pg in ctx.pages:
            if "appmsg_edit" in pg.url:
                return pg
    return None


def parse_title(batch_dir):
    files = glob.glob(os.path.join(batch_dir, "标题_*.md"))
    if not files:
        return None
    with open(files[0], encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if s and not s.startswith("#"):
                s = s.strip("*").strip()
                return s
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", default=None)
    ap.add_argument("--layout", choices=["grid", "long"], default="grid",
                    help="grid=4行×3列图间无字(默认)；long=旧版全宽图+认领文案+三段式")
    args = ap.parse_args()
    batch = args.batch or find_latest_batch()
    if not batch:
        print("NO_BATCH"); sys.exit(2)
    expected_title = parse_title(batch)

    p = sync_playwright().start()
    browser = p.chromium.connect_over_cdp(CDP, timeout=120000)
    page = find_editor(browser)
    if not page:
        print("NO_EDITOR"); p.stop(); sys.exit(2)
    page.bring_to_front()
    page.wait_for_timeout(800)

    data = page.evaluate("""() => {
        const pms = document.querySelectorAll('div.ProseMirror');
        let pm = pms[pms.length-1];
        const imgs = Array.from(pm.querySelectorAll('img')).filter(im => (im.src||'').includes('qpic.cn'));
        const uniqSrcs = new Set(imgs.map(im => im.src.split('?')[0]));
        const dims = imgs.map(im => ({ w: im.naturalWidth, h: im.naturalHeight,
            r: im.naturalWidth && im.naturalHeight ? +(im.naturalWidth/im.naturalHeight).toFixed(3) : 0 }));
        const rows = (function(){
            // ⚠️ 每个图片格内有微信插入的 0 宽占位 <img>（src 空），只能数 qpic 图，
            //    否则一行 3 张会被数成 6 张；同时剔除嵌套 flex 父级避免重复。
            const qn = el => Array.from(el.querySelectorAll('img')).filter(i => (i.src||'').includes('qpic.cn')).length;
            const isFlex = el => el && getComputedStyle(el).display === 'flex';
            return Array.from(pm.querySelectorAll('section'))
                .filter(s => isFlex(s) && qn(s) > 0)
                .filter(s => { let a = s.parentElement;
                    while (a && a !== pm) { if (a.tagName === 'SECTION' && isFlex(a)) return false; a = a.parentElement; }
                    return true; })
                .map(qn);
        })();
        const tEl = document.querySelector('#title');
        const aEl = document.querySelector('#author');
        return {
            imgCount: imgs.length,
            uniqCount: uniqSrcs.size,
            dims,
            rows,
            bodyText: (pm.innerText||''),
            titleVal: tEl ? tEl.value : '',
            authorVal: aEl ? aEl.value : ''
        };
    }""")
    p.stop()

    fails = []
    # 1. 去重后 qpic 图 == 12（微信同图自动多副本缓存,故以去重 src 为准）
    if data["uniqCount"] != 12:
        fails.append(f"正文独立图片={data['uniqCount']}（应为12，去重后 qpicSrc 数）")
    # 2. 每张是竖幅壁纸，无横图/封面误入
    for d in data["dims"]:
        if d["r"] > STRAY_RATIO:
            fails.append(f"疑似封面/横图误入正文: {d['w']}x{d['h']} ratio={d['r']}")
        elif not (WALL_MIN <= d["r"] <= WALL_MAX):
            fails.append(f"异常比例(非壁纸非封面?): {d['w']}x{d['h']} ratio={d['r']}")
    # 3. 标题
    if expected_title and data["titleVal"].strip() != expected_title.strip():
        fails.append(f"标题不符：正文='{data['titleVal']}' 期望='{expected_title}'")
    elif not data["titleVal"].strip():
        fails.append("标题为空")
    # 4. 作者
    if data["authorVal"].strip() != AUTHOR:
        fails.append(f"作者不符：'{data['authorVal']}'（应为'{AUTHOR}'）")

    body_txt = data["bodyText"].strip()
    if args.layout == "grid":
        # 5g. 每行恰 3 张（最后一行按余数）
        n = data["uniqCount"]
        expect_rows = [3] * (n // 3)
        if n % 3:
            expect_rows.append(n % 3)
        if data["rows"] != expect_rows:
            fails.append(f"每行张数={data['rows']}（期望{expect_rows}，flex 被洗掉或串行了）")
        # 6g. 图间不许夹文字：只允许末尾那一句互动引导
        if len(body_txt) > 80:
            fails.append(f"正文文字 {len(body_txt)} 字（宫格版应 ≤80 字，疑似串成长图版）: "
                         f"{body_txt[:50]}…")
    else:
        # 5. 12 星座文案
        missing = [s for s in SIGNS if s not in data["bodyText"]]
        if missing:
            fails.append(f"缺失认领文案星座: {missing}")
        # 6. 文末三段式互动（数据标准，模板 D）：三段缺一不可
        seg_save   = ["保存图片", "设为壁纸"]
        seg_share  = ["朋友圈", "猜我哪个星座"]
        seg_follow = ["设为星标", "每周三、周六更新"]
        if not any(k in data["bodyText"] for k in seg_save):
            fails.append("① 保存引导缺失（应在 12 张图之前）")
        if not any(k in data["bodyText"] for k in seg_share):
            fails.append("② 朋友圈扩散缺失（应在第 6 张图之后）")
        if not any(k in data["bodyText"] for k in seg_follow):
            fails.append("③ 关注沉淀缺失（应在文末底部）")

    print(f"版式: {args.layout}   正文图片数: {data['imgCount']}   独立: {data['uniqCount']}")
    for d in data["dims"]:
        tag = "⚠️误入" if d["r"] > STRAY_RATIO else ("?" if not (WALL_MIN<=d["r"]<=WALL_MAX) else "ok")
        print(f"  {d['w']}x{d['h']} ratio={d['r']} [{tag}]")
    print(f"每行张数: {data['rows']}   正文文字: {len(body_txt)} 字")
    print(f"标题: '{data['titleVal'][:40]}'")
    print(f"作者: '{data['authorVal']}'")

    if fails:
        print("\n❌ FAIL:")
        for f in fails:
            print("  - " + f)
        sys.exit(1)
    if args.layout == "grid":
        print("\n✅ PASS：12 张竖幅壁纸按 4 行 × 3 列排布、图间无字、标题作者正确")
    else:
        print("\n✅ PASS：正文=12张单张壁纸，无封面误入，标题/作者/文案/三段式互动齐全")
    sys.exit(0)


if __name__ == "__main__":
    main()
