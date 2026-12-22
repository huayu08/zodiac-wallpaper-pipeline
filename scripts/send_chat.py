# -*- coding: utf-8 -*-
"""往 ChatGPT 当前会话发一条消息（真人方式：真实聚焦 + Ctrl+V 粘贴 + 真实发送按钮）。

为什么不用命令行直接传中文：Git Bash 传 UTF-8 argv 给 Windows Python 会丢（坑⑲）。
所以文本从**文件**读，命令行只传 ASCII 路径。

用法：
  python send_chat.py --file C:/path/to/msg.txt
  echo "文本" > /tmp/m.txt && python send_chat.py --file /tmp/m.txt
"""
import sys
import argparse
from playwright.sync_api import sync_playwright
import pyperclip

CDP = "http://127.0.0.1:9222"

ap = argparse.ArgumentParser()
ap.add_argument("--file", required=True)
ap.add_argument("--reload", action="store_true", help="发送前先刷新页面")
args = ap.parse_args()

with open(args.file, encoding="utf-8") as f:
    TEXT = f.read().strip()
if not TEXT:
    print("EMPTY_TEXT")
    raise SystemExit(1)

p = sync_playwright().start()
b = p.chromium.connect_over_cdp(CDP)
pg = None
for ctx in b.contexts:
    for x in ctx.pages:
        if "chatgpt.com" in x.url.lower():
            pg = x
            break
    if pg:
        break
if not pg:
    print("NO_CHAT_PAGE")
    raise SystemExit(1)
pg.bring_to_front()
pg.wait_for_timeout(800)

if args.reload:
    pg.reload(wait_until="domcontentloaded", timeout=60000)
    pg.wait_for_timeout(6000)

ce = pg.locator('div#prompt-textarea.ProseMirror').first
ce.click()
pg.wait_for_timeout(400)
pyperclip.copy(TEXT)
pg.keyboard.press("Control+V")
pg.wait_for_timeout(1000)
n = pg.evaluate("() => ((document.querySelector('div#prompt-textarea.ProseMirror')||{}).innerText||'').length")
print("COMPOSER_LEN %d" % n)
if n < 4:
    print("PASTE_FAILED")
    raise SystemExit(2)

# 2026-09-19：send-button testid 已移除，发送按钮改为 composer-submit-button-color
btn = None
for sel in ('button.composer-submit-button-color[aria-label*="发送"]',
            'button.composer-submit-button-color[aria-label*="Send"]',
            'button.composer-submit-button-color:not([data-testid="stop-button"])'):
    try:
        cand = pg.locator(sel).first
        cand.wait_for(state="visible", timeout=8000)
        if cand.get_attribute("data-testid") != "stop-button":
            btn = cand
            break
    except Exception:
        continue
if btn is None:
    print("NO_SEND_BUTTON")
    raise SystemExit(3)
btn.click(timeout=10000)
pg.wait_for_timeout(2000)
print("SENT")
p.stop()
