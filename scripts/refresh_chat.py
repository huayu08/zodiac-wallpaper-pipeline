"""刷新 ChatGPT 页面。"""
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"


def find_chat_page(browser):
    for ctx in browser.contexts:
        for pg in ctx.pages:
            u = pg.url.lower()
            if "chat.openai.com" in u or "chatgpt.com" in u:
                return pg
    return None


def main():
    p = sync_playwright().start()
    browser = p.chromium.connect_over_cdp(CDP)
    page = find_chat_page(browser)
    if not page:
        print("NO_CHAT_PAGE")
        p.stop()
        return
    page.bring_to_front()
    page.wait_for_timeout(500)
    page.reload()
    page.wait_for_timeout(2000)
    print("REFRESHED")
    p.stop()


if __name__ == "__main__":
    main()
