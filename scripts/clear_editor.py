"""清空公众号编辑器正文（删除调试残留图片），不动已发布内容。"""
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"

def find_editor(browser):
    for ctx in browser.contexts:
        for pg in ctx.pages:
            u = pg.url
            if "mp.weixin.qq.com" in u and "appmsg_edit" in u:
                return pg
    return None

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp(CDP)
    pg = find_editor(b)
    if not pg:
        print("NO_EDITOR"); b.stop(); raise SystemExit
    pg.bring_to_front()
    # 聚焦正文并全选删除
    pg.evaluate("""() => {
        const pms = document.querySelectorAll('div.ProseMirror');
        let pm = pms[pms.length-1];
        pm.focus();
    }""")
    pg.wait_for_timeout(300)
    pg.keyboard.press("Control+a")
    pg.wait_for_timeout(300)
    pg.keyboard.press("Delete")
    pg.wait_for_timeout(800)
    # 校验
    res = pg.evaluate("""() => {
        const pms = document.querySelectorAll('div.ProseMirror');
        let pm = pms[pms.length-1];
        const imgs = pm.querySelectorAll('img').length;
        const txt = (pm.innerText||'').trim().length;
        return {imgs, txt};
    }""")
    print("AFTER_CLEAR:", res)
    b.stop()
