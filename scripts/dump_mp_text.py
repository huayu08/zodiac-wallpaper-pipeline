"""导出公众号正文完整 innerText 与块结构。"""
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"


def find_mp(browser):
    for ctx in browser.contexts:
        for pg in ctx.pages:
            if "appmsg_edit" in pg.url:
                return pg
    return None


def main():
    p = sync_playwright().start()
    browser = p.chromium.connect_over_cdp(CDP)
    page = find_mp(browser)
    if not page:
        print("NO_MP_EDIT")
        p.stop()
        return
    page.bring_to_front()
    page.wait_for_timeout(1000)
    info = page.evaluate("""() => {
        const pms = document.querySelectorAll('div.ProseMirror');
        let pm = pms[pms.length-1];
        const blocks = [];
        pm.childNodes.forEach(n => {
            const tag = n.nodeType === 1 ? n.tagName : '#text';
            const txt = (n.textContent||'').trim().slice(0,40);
            const hasImg = n.querySelector && n.querySelector('img') ? 1 : 0;
            blocks.push(tag + (hasImg?'(img)':'') + ':' + txt);
        });
        return { childCount: pm.childNodes.length, blocks, fullText: (pm.innerText||'').slice(0,300) };
    }""")
    print("childCount:", info['childCount'])
    for b in info['blocks']:
        print("  ", b)
    print("FULLTEXT:", repr(info['fullText']))
    p.stop()


if __name__ == "__main__":
    main()
