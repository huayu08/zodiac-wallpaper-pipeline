"""只读：从公众号首页点击草稿箱，列出草稿标题。"""
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"

def find_mp_home(browser):
    for ctx in browser.contexts:
        for pg in ctx.pages:
            u = pg.url
            if "mp.weixin.qq.com" in u and "appmsg_edit" not in u and "home" in u:
                return pg
    return None

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp(CDP)
    pg = find_mp_home(b)
    if not pg:
        print("NO_MP_HOME"); p.stop(); raise SystemExit
    # 真实点击草稿箱菜单（核心规则 #7：不用 DOM 合成点击）
    try:
        pg.locator('text=草稿箱').first.click(timeout=8000)
        clicked = "草稿箱"
    except Exception:
        clicked = None
    print("CLICKED:", clicked)
    pg.wait_for_timeout(4000)
    info = pg.evaluate("""() => {
        const all = document.body.innerText || '';
        const lines = all.split('\\n').map(s=>s.trim()).filter(Boolean);
        const star = lines.filter(l => l.includes('星座'));
        return {hasStar: all.includes('星座'), starLines: star};
    }""")
    print("HAS_STAR:", info["hasStar"])
    print("STAR_LINES:", info["starLines"][:10])
    p.stop()
