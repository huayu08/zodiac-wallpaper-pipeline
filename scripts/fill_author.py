"""填作者：点击作者输入框 → 选历史第一项「关注👉」"""
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"


def main():
    p = sync_playwright().start()
    browser = p.chromium.connect_over_cdp(CDP, timeout=120000)
    page = None
    for ctx in browser.contexts:
        for pg in ctx.pages:
            if "appmsg_edit" in pg.url:
                try:
                    t = pg.evaluate("() => { const el = document.querySelector('#title'); return el ? el.value : ''; }")
                except Exception:
                    t = ""
                if t:
                    page = pg
                    break
    if not page:
        print("NO_EDIT_PAGE")
        p.stop()
        return
    page.bring_to_front()
    page.wait_for_timeout(1500)

    # 1) 点击作者输入框，触发历史下拉
    r = page.evaluate(
        """() => {
            const au = document.querySelector('#author, input[placeholder*="作者"]');
            if (!au) return 'NO_EL';
            au.scrollIntoView({ block: 'center' });
            au.focus();
            au.click();
            return 'CLICKED';
        }"""
    )
    print("点击作者框:", r)
    page.wait_for_timeout(1500)

    # 2) 查找下拉历史选项
    opt = page.evaluate(
        """() => {
            const cands = [];
            document.querySelectorAll('li, .weui-desktop-dropdown__menu-item, [class*="dropdown"] *, [class*="history"] *, [class*="select"] *').forEach(el => {
                if (el.children.length === 0) {
                    const t = (el.textContent || '').trim();
                    if (t && t.length < 20 && el.offsetParent !== null) cands.push(t);
                }
            });
            return [...new Set(cands)].slice(0, 15);
        }"""
    )
    print("下拉候选:", opt)

    # 3) 点击含「关注」的选项（或第一个）
    clicked = page.evaluate(
        """() => {
            const els = document.querySelectorAll('li, .weui-desktop-dropdown__menu-item, [class*="dropdown"] *, [class*="history"] *, [class*="select"] *');
            let first = null;
            for (const el of els) {
                if (el.children.length === 0 && el.offsetParent !== null) {
                    const t = (el.textContent || '').trim();
                    if (!t || t.length > 20) continue;
                    if (!first) first = el;
                    if (t.includes('关注')) { el.click(); return 'CLICKED:' + t; }
                }
            }
            if (first) { const t = first.textContent.trim(); first.click(); return 'CLICKED_FIRST:' + t; }
            return 'NOT_FOUND';
        }"""
    )
    print("选择:", clicked)
    page.wait_for_timeout(1000)

    val = page.evaluate("() => { const au = document.querySelector('#author, input[placeholder*=\"作者\"]'); return au ? au.value : 'NO_EL'; }")
    print("作者值:", repr(val))

    # 若还没值，直接 JS 赋值兜底
    if not val:
        # 真实操作：点击作者框聚焦 -> Ctrl+V 粘贴（避免底层注入）
        try:
            import pyperclip
            pyperclip.copy('关注👉')
            page.locator('#author, input[placeholder*="作者"]').first.click()
            page.wait_for_timeout(300)
            page.keyboard.press('Control+v')
            page.wait_for_timeout(400)
            r2 = 'PASTE_OK'
        except Exception:
            page.locator('#author, input[placeholder*="作者"]').first.click()
            page.keyboard.type('关注👉', delay=20)
            r2 = 'TYPE_OK'
        print("JS兜底:", r2)
        page.wait_for_timeout(800)
        val = page.evaluate("() => { const au = document.querySelector('#author, input[placeholder*=\"作者\"]'); return au ? au.value : ''; }")
        print("作者值(兜底后):", repr(val))
    p.stop()


if __name__ == "__main__":
    main()
