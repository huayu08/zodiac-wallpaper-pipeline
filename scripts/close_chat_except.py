"""关闭所有 chatgpt 页签，仅保留 url 含给定 id 子串的（缺省保留全部）。
用法：
  python close_chat_except.py <keep_id子串>
"""
import sys
from playwright.sync_api import sync_playwright

CDP = "http://127.0.0.1:9222"
KEEP = sys.argv[1] if len(sys.argv) > 1 else None


def main():
    p = sync_playwright().start()
    b = p.chromium.connect_over_cdp(CDP)
    closed = 0
    for c in b.contexts:
        for pg in list(c.pages):
            u = pg.url.lower()
            if ("chatgpt.com" in u or "chat.openai.com" in u):
                if KEEP and KEEP in pg.url:
                    continue
                try:
                    pg.close(); closed += 1
                except Exception as e:
                    print(f"CLOSE_FAIL: {e}")
    print(f"CLOSED={closed}")
    p.stop()


if __name__ == "__main__":
    main()
