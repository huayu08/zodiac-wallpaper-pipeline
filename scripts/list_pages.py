"""列出当前所有浏览器页面的 URL 与标题。"""
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"


def main():
    p = sync_playwright().start()
    browser = p.chromium.connect_over_cdp(CDP, timeout=120000)
    for ctx in browser.contexts:
        for i, pg in enumerate(ctx.pages):
            print(f"[{i}] {pg.url[:90]} | {pg.title()[:30]}")
    p.stop()


if __name__ == "__main__":
    main()
