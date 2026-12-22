"""去公众号草稿箱，列出全部草稿卡片（标题/更新时间/缩略图数），并匹配本批目标标题。

目标标题自动从**最新批次文件夹**的 `标题_*.md` 读取（不写死，避免串批次）。
"""
import os
import glob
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


EXPECT_TITLE = latest_title()


def find_mp(browser):
    for ctx in browser.contexts:
        for pg in ctx.pages:
            if "mp.weixin.qq.com" in pg.url:
                return pg
    return None


def main():
    print("本批目标标题: %s" % (EXPECT_TITLE or "(未找到)"), flush=True)
    p = sync_playwright().start()
    browser = p.chromium.connect_over_cdp(CDP)
    page = find_mp(browser)
    if not page:
        print("NO_MP_PAGE", flush=True)
        p.stop()
        return
    page.bring_to_front()
    token = ""
    for part in page.url.split("&"):
        if part.startswith("token="):
            token = part
    list_url = f"https://mp.weixin.qq.com/cgi-bin/appmsg?begin=0&count=20&t=media/appmsg_list&type=77&action=list_card&lang=zh_CN&{token}"
    page.goto(list_url, wait_until="domcontentloaded")
    page.wait_for_timeout(6000)

    cards = page.evaluate(
        """(exp) => {
            const out = { all: [], hasExpected: false, expectedImgs: 0 };
            const cs = document.querySelectorAll('.weui-desktop-card');
            cs.forEach(c => {
                const t = (c.innerText || '').replace(/\\s+/g, ' ').trim();
                // 提取标题行与更新时间
                const titleMatch = t.match(/^(.{4,60}?)\\s*(更新于[^\\s]+)?/);
                const title = titleMatch ? titleMatch[1] : t.slice(0, 40);
                const upd = (t.match(/更新于\\s*([0-9：:]+)/) || [])[1] || '';
                const imgs = c.querySelectorAll('img').length;
                out.all.push({ title: title.slice(0, 50), upd, imgs });
                if (t.includes(exp)) { out.hasExpected = true; out.expectedImgs = imgs; }
            });
            return out;
        }""",
        EXPECT_TITLE,
    )
    print("=== 草稿箱全部卡片 ===", flush=True)
    for i, c in enumerate(cards["all"]):
        print(f"  [{i}] 标题:{c['title']} | 更新:{c['upd']} | 缩略图:{c['imgs']}", flush=True)
    print("找到目标标题:", cards["hasExpected"], "| 目标缩略图数:", cards["expectedImgs"], flush=True)
    page.screenshot(path="wechat_draftlist.png")
    print("DRAFT_CHECK_DONE", flush=True)
    p.stop()


if __name__ == "__main__":
    main()
